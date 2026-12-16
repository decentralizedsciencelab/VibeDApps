import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { AlertCircle, ArrowLeft, Download, RefreshCw, Sparkles } from 'lucide-react'
import { browseProject, downloadUrl, getProject, listProjects } from '../api'
import FileTree from './FileTree'
import FileViewer from './FileViewer'

function formatDate(iso) {
  if (!iso) return '—'
  const d = new Date(iso)
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleString()
}

function ErrorLine({ message }) {
  return (
    <p className="flex items-center gap-2 text-sm text-red-700 dark:text-red-400">
      <AlertCircle className="h-4 w-4" /> {message}
    </p>
  )
}

function ProjectList() {
  const navigate = useNavigate()
  const [projects, setProjects] = useState(null)
  const [error, setError] = useState(null)

  const load = useCallback(() => {
    setError(null)
    listProjects()
      .then((r) => setProjects(r.projects))
      .catch((e) => setError(e.message))
  }, [])

  useEffect(() => { load() }, [load])

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold">Projects</h1>
        <button type="button" className="btn-secondary" onClick={load}>
          <RefreshCw className="h-4 w-4" /> Refresh
        </button>
      </div>
      {error && <ErrorLine message={`Could not load projects: ${error}`} />}
      {projects && projects.length === 0 && (
        <div className="card text-sm text-gray-600 dark:text-gray-400">
          No projects yet.{' '}
          <Link to="/generate" className="inline-flex items-center gap-1 font-medium text-primary-600 underline">
            <Sparkles className="h-4 w-4" /> Create a DApp
          </Link>
        </div>
      )}
      {projects && projects.length > 0 && (
        <div className="card overflow-x-auto p-0">
          <table className="w-full text-sm">
            <thead className="bg-gray-50 text-left text-xs uppercase tracking-wide text-gray-500 dark:bg-gray-950">
              <tr>
                <th className="px-4 py-2">Name</th>
                <th className="px-4 py-2">Contract</th>
                <th className="px-4 py-2">Strategy</th>
                <th className="px-4 py-2">Created</th>
                <th className="px-4 py-2">ID</th>
              </tr>
            </thead>
            <tbody>
              {projects.map((p) => (
                <tr
                  key={p.id}
                  onClick={() => navigate(`/projects/${p.id}`)}
                  className="cursor-pointer border-t border-gray-100 hover:bg-gray-50 dark:border-gray-800 dark:hover:bg-gray-800/60"
                >
                  <td className="px-4 py-2 font-medium">
                    <Link
                      to={`/projects/${p.id}`}
                      onClick={(e) => e.stopPropagation()}
                      className="rounded hover:underline focus:outline-none focus-visible:ring-2 focus-visible:ring-primary-500"
                    >
                      {p.name ?? '—'}
                    </Link>
                  </td>
                  <td className="px-4 py-2">{p.contractType ?? '—'}</td>
                  <td className="px-4 py-2">{p.generationStrategy ?? '—'}</td>
                  <td className="px-4 py-2">{formatDate(p.createdAt)}</td>
                  <td className="px-4 py-2 font-mono text-xs text-gray-500">{p.id}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}

function ProjectDetail({ id }) {
  const [meta, setMeta] = useState(null)
  const [files, setFiles] = useState(null)
  const [error, setError] = useState(null)
  const [selected, setSelected] = useState(null)

  useEffect(() => {
    let cancelled = false
    setMeta(null)
    setFiles(null)
    setSelected(null)
    setError(null)
    Promise.all([getProject(id), browseProject(id)])
      .then(([m, b]) => {
        if (cancelled) return
        setMeta(m)
        setFiles(b.files)
      })
      .catch((e) => !cancelled && setError(e.status === 404 ? 'Project not found.' : e.message))
    return () => { cancelled = true }
  }, [id])

  if (error) {
    return (
      <div className="space-y-4">
        <Link to="/projects" className="btn-secondary"><ArrowLeft className="h-4 w-4" /> All projects</Link>
        <ErrorLine message={error} />
      </div>
    )
  }
  if (!meta || !files) return <p className="text-sm text-gray-500">Loading project…</p>

  const spec = meta.spec ?? {}
  const facts = [
    ['Contract', spec.contractType],
    ['Backend', spec.backendType && `${spec.backendType} (${spec.backendLanguage})`],
    ['Frontend', spec.frontendFramework],
    ['Strategy', meta.generation_strategy],
    ['Audit risk', meta.audit_risk_level],
    ['Created', formatDate(meta.created_at)],
  ]

  return (
    <div className="space-y-5">
      <Link to="/projects" className="inline-flex items-center gap-1 text-sm text-gray-600 hover:underline dark:text-gray-400">
        <ArrowLeft className="h-4 w-4" /> All projects
      </Link>
      <div className="card space-y-3">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold">{spec.projectName ?? id}</h1>
            {spec.projectDescription && <p className="text-gray-600 dark:text-gray-400">{spec.projectDescription}</p>}
          </div>
          <a href={downloadUrl(id)} download className="btn-primary">
            <Download className="h-4 w-4" /> Download zip
          </a>
        </div>
        <dl className="grid grid-cols-2 gap-x-6 gap-y-1 text-sm sm:grid-cols-3">
          {facts.map(([k, v]) => (
            <div key={k} className="flex gap-2">
              <dt className="text-gray-500">{k}</dt>
              <dd className="font-medium">{v ?? '—'}</dd>
            </div>
          ))}
        </dl>
      </div>
      <div className="grid gap-4 lg:grid-cols-[minmax(14rem,1fr)_3fr]">
        <div className="card overflow-auto">
          <FileTree entries={files} selected={selected} onSelect={setSelected} />
        </div>
        {selected ? (
          <FileViewer projectId={id} path={selected} />
        ) : (
          <div className="card text-sm text-gray-600 dark:text-gray-400">Select a file to view it.</div>
        )}
      </div>
    </div>
  )
}

export default function Projects() {
  const { id } = useParams()
  return id ? <ProjectDetail id={id} /> : <ProjectList />
}
