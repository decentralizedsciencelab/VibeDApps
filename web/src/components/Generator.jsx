import { useCallback, useEffect, useState } from 'react'
import { AlertCircle, Play } from 'lucide-react'
import { getOptions, getTools, startGeneration } from '../api'
import ProgressPanel from './ProgressPanel'

const ACTIVE_JOB_KEY = 'vibedapps-active-job'

function readActiveJob() {
  try {
    return sessionStorage.getItem(ACTIVE_JOB_KEY)
  } catch {
    return null
  }
}

function writeActiveJob(jobId) {
  try {
    if (jobId) sessionStorage.setItem(ACTIVE_JOB_KEY, jobId)
    else sessionStorage.removeItem(ACTIVE_JOB_KEY)
  } catch {
    // storage unavailable; the job is still tracked in component state
  }
}

function initialForm(options) {
  const contractType = 'erc20'
  const backendType = 'express'
  return {
    projectName: '',
    projectDescription: '',
    contractType,
    contractFeatures: Object.fromEntries(options.contractTypes[contractType].map((f) => [f, false])),
    backendType,
    backendLanguage: options.backends[backendType],
    frontendFramework: options.frontends[0],
    uiComponents: { darkMode: true, wallets: [options.wallets[0]] },
    securityChecks: { enabled: true },
    deploymentOptions: { network: options.networks[0] },
    generationStrategy: options.strategies[0],
  }
}

function Section({ title, children }) {
  return (
    <section className="card space-y-4">
      <h2 className="font-semibold">{title}</h2>
      {children}
    </section>
  )
}

function Select({ id, label, value, onChange, choices }) {
  return (
    <div>
      <label htmlFor={id} className="label">{label}</label>
      <select id={id} className="input" value={value} onChange={(e) => onChange(e.target.value)}>
        {choices.map((c) => <option key={c} value={c}>{c}</option>)}
      </select>
    </div>
  )
}

function Check({ id, label, checked, onChange }) {
  return (
    <label htmlFor={id} className="flex items-center gap-2 text-sm">
      <input id={id} type="checkbox" className="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} />
      {label}
    </label>
  )
}

export default function Generator() {
  const [options, setOptions] = useState(null)
  const [tools, setTools] = useState(null)
  const [loadError, setLoadError] = useState(null)
  const [form, setForm] = useState(null)
  const [submitError, setSubmitError] = useState(null)
  const [jobId, setJobId] = useState(readActiveJob)
  const [busy, setBusy] = useState(() => readActiveJob() !== null)

  useEffect(() => {
    let cancelled = false
    Promise.all([getOptions(), getTools()])
      .then(([opts, t]) => {
        if (cancelled) return
        setOptions(opts)
        setTools(t.tools)
        setForm(initialForm(opts))
      })
      .catch((e) => !cancelled && setLoadError(e.message))
    return () => { cancelled = true }
  }, [])

  const onFinished = useCallback(() => {
    writeActiveJob(null)
    setBusy(false)
  }, [])

  if (loadError) {
    return (
      <p className="flex items-center gap-2 text-red-700 dark:text-red-400">
        <AlertCircle className="h-4 w-4" /> Could not reach the server: {loadError}
      </p>
    )
  }
  if (!options || !form) return <p className="text-sm text-gray-500">Loading options…</p>

  const update = (patch) => setForm((f) => ({ ...f, ...patch }))

  const setContractType = (contractType) =>
    update({
      contractType,
      contractFeatures: Object.fromEntries(options.contractTypes[contractType].map((f) => [f, false])),
    })

  const setBackendType = (backendType) => update({ backendType, backendLanguage: options.backends[backendType] })

  const toggleWallet = (wallet, on) =>
    update({
      uiComponents: {
        ...form.uiComponents,
        wallets: on
          ? [...form.uiComponents.wallets, wallet]
          : form.uiComponents.wallets.filter((w) => w !== wallet),
      },
    })

  const walletsMissing = form.uiComponents.wallets.length === 0

  async function submit(e) {
    e.preventDefault()
    setSubmitError(null)
    if (walletsMissing) {
      setSubmitError('Pick at least one wallet.')
      return
    }
    setBusy(true)
    setJobId(null)
    try {
      const { job_id } = await startGeneration(form)
      writeActiveJob(job_id)
      setJobId(job_id)
    } catch (err) {
      setSubmitError(err.message)
      setBusy(false)
    }
  }

  const features = options.contractTypes[form.contractType]

  return (
    <div className="grid gap-6 lg:grid-cols-[2fr_1fr]">
      <form onSubmit={submit} className="space-y-5">
        <Section title="Project">
          <div>
            <label htmlFor="projectName" className="label">Name</label>
            <input
              id="projectName"
              className="input"
              value={form.projectName}
              onChange={(e) => update({ projectName: e.target.value })}
              placeholder="MyToken"
              required
            />
          </div>
          <div>
            <label htmlFor="projectDescription" className="label">Description</label>
            <textarea
              id="projectDescription"
              className="input"
              rows={3}
              value={form.projectDescription}
              onChange={(e) => update({ projectDescription: e.target.value })}
              placeholder="An ERC20 token with minting and burning"
            />
          </div>
        </Section>

        <Section title="Smart contract">
          <Select id="contractType" label="Contract type" value={form.contractType}
                  onChange={setContractType} choices={Object.keys(options.contractTypes)} />
          {features.length > 0 ? (
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
              {features.map((f) => (
                <Check
                  key={f}
                  id={`feature-${f}`}
                  label={f}
                  checked={form.contractFeatures[f]}
                  onChange={(on) => update({ contractFeatures: { ...form.contractFeatures, [f]: on } })}
                />
              ))}
            </div>
          ) : (
            <p className="text-sm text-gray-500">Custom contracts take their features from the description.</p>
          )}
        </Section>

        <Section title="Backend">
          <div className="grid gap-4 sm:grid-cols-2">
            <Select id="backendType" label="Framework" value={form.backendType}
                    onChange={setBackendType} choices={Object.keys(options.backends)} />
            <div>
              <label htmlFor="backendLanguage" className="label">Language</label>
              <input id="backendLanguage" className="input" value={form.backendLanguage} readOnly />
            </div>
          </div>
        </Section>

        <Section title="Frontend">
          <Select id="frontendFramework" label="Framework" value={form.frontendFramework}
                  onChange={(v) => update({ frontendFramework: v })} choices={options.frontends} />
          <Check id="darkMode" label="Dark mode" checked={form.uiComponents.darkMode}
                 onChange={(on) => update({ uiComponents: { ...form.uiComponents, darkMode: on } })} />
          <div>
            <span className="label">Wallets</span>
            <div className="flex flex-wrap gap-4">
              {options.wallets.map((w) => (
                <Check key={w} id={`wallet-${w}`} label={w}
                       checked={form.uiComponents.wallets.includes(w)}
                       onChange={(on) => toggleWallet(w, on)} />
              ))}
            </div>
            {walletsMissing && <p className="mt-1 text-xs text-red-600">Pick at least one wallet.</p>}
          </div>
        </Section>

        <Section title="Security and deployment">
          <Check id="securityEnabled" label="Run the security audit" checked={form.securityChecks.enabled}
                 onChange={(on) => update({ securityChecks: { enabled: on } })} />
          <Select id="network" label="Deployment network" value={form.deploymentOptions.network}
                  onChange={(v) => update({ deploymentOptions: { network: v } })} choices={options.networks} />
        </Section>

        <Section title="Generation strategy">
          <Select id="generationStrategy" label="Strategy" value={form.generationStrategy}
                  onChange={(v) => update({ generationStrategy: v })} choices={options.strategies} />
          <p className="text-xs text-gray-500">
            {tools && tools.length > 0
              ? `Detected tools: ${tools.join(', ')}. "auto" picks tool-based generation for standard contracts.`
              : 'No dev tools detected (Hardhat/Foundry); tool-based generation will fall back to LLM-only.'}
          </p>
        </Section>

        {submitError && (
          <p className="flex items-start gap-2 text-sm text-red-700 dark:text-red-400">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" /> {submitError}
          </p>
        )}

        <button type="submit" className="btn-primary" disabled={busy}>
          <Play className="h-4 w-4" /> {busy ? 'Generating…' : 'Generate'}
        </button>
      </form>

      <aside className="space-y-4 lg:sticky lg:top-6 lg:self-start">
        {jobId ? (
          <ProgressPanel jobId={jobId} onFinished={onFinished} />
        ) : (
          <div className="card text-sm text-gray-600 dark:text-gray-400">
            Progress shows here once you submit. One generation runs at a time; extra submissions queue.
          </div>
        )}
      </aside>
    </div>
  )
}
