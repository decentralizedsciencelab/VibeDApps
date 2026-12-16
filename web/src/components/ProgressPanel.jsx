import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { AlertCircle, CheckCircle2, Loader2 } from 'lucide-react'
import { getStatus } from '../api'

const POLL_MS = 1000

const STAGE_LABELS = {
  generating_contract: 'Generating smart contract',
  auditing_contract: 'Auditing contract',
  generating_backend: 'Generating backend',
  generating_frontend: 'Generating frontend',
  generating_tests: 'Generating tests',
  integrating: 'Integrating project',
  complete: 'Complete',
}

export default function ProgressPanel({ jobId, onFinished }) {
  const [job, setJob] = useState(null)
  const [pollError, setPollError] = useState(null)

  useEffect(() => {
    let cancelled = false
    let timer

    async function poll() {
      try {
        const next = await getStatus(jobId)
        if (cancelled) return
        setJob(next)
        setPollError(null)
        if (next.status === 'complete' || next.status === 'failed') {
          onFinished?.(next)
          return
        }
      } catch (e) {
        if (cancelled) return
        if (e.status >= 400 && e.status < 500) {
          const failed = {
            status: 'failed',
            error: `Job no longer exists on the server (it may have restarted): ${e.message}`,
          }
          setJob(failed)
          setPollError(null)
          onFinished?.(failed)
          return
        }
        setPollError(e.message)
      }
      timer = setTimeout(poll, POLL_MS)
    }

    poll()
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [jobId, onFinished])

  if (!job) {
    return (
      <div className="card flex items-center gap-2 text-sm">
        <Loader2 className="h-4 w-4 animate-spin" /> Submitting…
      </div>
    )
  }

  const stageLabel = job.stage ? STAGE_LABELS[job.stage] ?? job.stage : null

  return (
    <div className="card space-y-3">
      {job.status === 'queued' && (
        <p className="flex items-center gap-2 text-sm">
          <Loader2 className="h-4 w-4 animate-spin" /> Queued — another generation is running; yours starts when it finishes.
        </p>
      )}
      {job.status === 'running' && (
        <p className="flex items-center gap-2 text-sm">
          <Loader2 className="h-4 w-4 animate-spin" /> {stageLabel ?? 'Starting…'}
        </p>
      )}
      {job.status === 'complete' && (
        <p className="flex items-center gap-2 text-sm text-green-700 dark:text-green-400">
          <CheckCircle2 className="h-4 w-4" /> Generation complete.{' '}
          <Link to={`/projects/${job.project_id}`} className="font-medium underline">
            Open project {job.project_id}
          </Link>
        </p>
      )}
      {job.status === 'failed' && (
        <p className="flex items-start gap-2 text-sm text-red-700 dark:text-red-400">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" /> Generation failed: {job.error}
        </p>
      )}
      {job.status !== 'failed' && (
        <div className="h-2 w-full overflow-hidden rounded-full bg-gray-200 dark:bg-gray-800">
          <div
            className="h-full bg-primary-600 transition-all"
            style={{ width: `${job.progress}%` }}
            role="progressbar"
            aria-valuenow={job.progress}
            aria-valuemin="0"
            aria-valuemax="100"
          />
        </div>
      )}
      {pollError && <p className="text-xs text-gray-500">Lost contact with the server: {pollError}. Retrying…</p>}
    </div>
  )
}
