// Thin fetch wrapper. API key + user name are stored in localStorage (Settings bar).
export async function api(method, path, body) {
  const headers = { 'Content-Type': 'application/json' }
  const key = localStorage.getItem('tdm.apiKey')
  const user = localStorage.getItem('tdm.user')
  if (key) headers['X-API-Key'] = key
  if (user) headers['X-User'] = user
  const res = await fetch(path, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) })
  if (!res.ok) {
    let msg = await res.text()
    try { msg = JSON.stringify(JSON.parse(msg).detail) } catch { /* plain text */ }
    throw new Error(`${res.status}: ${msg}`)
  }
  return res.status === 204 ? null : res.json()
}

export const clean = (o) => Object.fromEntries(Object.entries(o).filter(([, v]) => v !== '' && v != null))

export function download(name, data) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }))
  const a = Object.assign(document.createElement('a'), { href: url, download: name })
  a.click()
  URL.revokeObjectURL(url)
}
