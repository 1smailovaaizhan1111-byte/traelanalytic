const qs = (params) => {
  const p = new URLSearchParams()
  Object.entries(params).forEach(([k, v]) => { if (v) p.set(k, v) })
  const s = p.toString()
  return s ? `?${s}` : ''
}

async function get(path) {
  const r = await fetch(path)
  if (!r.ok) throw new Error(`${r.status} ${await r.text()}`)
  return r.json()
}

export const api = {
  filters: () => get('/api/filters'),
  sources: () => get('/api/sources'),
  dashboard: (f) => get('/api/dashboard' + qs({ date_from: f.dateFrom, date_to: f.dateTo, post: f.post, keyword: f.keyword })),
}
