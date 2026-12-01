// Thin client for the FastAPI backend (app/api.py). All calls are JSON.
async function req(path, body) {
  const r = await fetch(path, body === undefined ? {} : {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  })
  if (!r.ok) {
    let msg = r.statusText
    try { msg = (await r.json()).detail || msg } catch { /* not JSON */ }
    throw new Error(msg)
  }
  return r.json()
}

export const api = {
  samples: () => req('/api/samples'),
  taxonomy: () => req('/api/taxonomy'),
  defaultShop: () => req('/api/shop/default'),
  shops: () => req('/api/shops'),
  shopDefaults: () => req('/api/shop/defaults'),
  status: () => req('/api/status'),
  convertStart: (name, data) => req('/api/convert', { name, data }),
  convertPoll: (jobId) => req(`/api/convert/${encodeURIComponent(jobId)}`),
  build: (code, intents) => req('/api/build', { code, intents }),
  analyze: (body) => req('/api/analyze', body),
  fixCosts: (body) => req('/api/fix_costs', body),
  fix: (body) => req('/api/fix', body),
  fixAll: (body) => req('/api/fix_all', body),
  review: (body) => req('/api/review', body),
}
