// Thin client for the JSON API served by `vibedapps serve`.
// Relative URLs work from the Python server; VITE_API_URL overrides for `npm run dev`.
const BASE = (import.meta.env.VITE_API_URL ?? '').replace(/\/$/, '')

async function request(path, options) {
  const response = await fetch(`${BASE}${path}`, options)
  if (!response.ok) {
    let detail = response.statusText
    try {
      const body = await response.json()
      if (body && body.detail) {
        detail = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail)
      }
    } catch {
      // body was not JSON; keep statusText
    }
    const error = new Error(detail)
    error.status = response.status
    throw error
  }
  return response.json()
}

export const getOptions = () => request('/api/options')
export const getTools = () => request('/api/tools')
export const startGeneration = (spec) =>
  request('/api/generate', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(spec),
  })
export const getStatus = (jobId) => request(`/api/status/${encodeURIComponent(jobId)}`)
export const listProjects = () => request('/api/projects')
export const getProject = (id) => request(`/api/projects/${encodeURIComponent(id)}`)
export const browseProject = (id) => request(`/api/browse/${encodeURIComponent(id)}`)
export const getFile = (id, path) =>
  request(`/api/file/${encodeURIComponent(id)}?path=${encodeURIComponent(path)}`)
export const downloadUrl = (id) => `${BASE}/api/download/${encodeURIComponent(id)}`
