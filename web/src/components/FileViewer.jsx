import { useEffect, useState } from 'react'
import { getFile } from '../api'

export default function FileViewer({ projectId, path }) {
  const [state, setState] = useState({ loading: true })

  useEffect(() => {
    let cancelled = false
    setState({ loading: true })
    getFile(projectId, path)
      .then((file) => !cancelled && setState({ content: file.content }))
      .catch((e) => {
        if (cancelled) return
        if (e.status === 413) setState({ message: 'File too large to display.' })
        else if (e.status === 415) setState({ message: 'Binary file.' })
        else setState({ message: `Could not load file: ${e.message}` })
      })
    return () => { cancelled = true }
  }, [projectId, path])

  return (
    <div className="card overflow-hidden p-0">
      <div className="border-b border-gray-200 px-4 py-2 font-mono text-xs text-gray-600 dark:border-gray-800 dark:text-gray-400">
        {path}
      </div>
      {state.loading && <p className="p-4 text-sm text-gray-500">Loading…</p>}
      {state.message && <p className="p-4 text-sm text-gray-500">{state.message}</p>}
      {state.content !== undefined && (
        <pre className="max-h-[70vh] overflow-auto p-4 font-mono text-xs leading-relaxed">{state.content}</pre>
      )}
    </div>
  )
}
