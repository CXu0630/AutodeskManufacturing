// Thin client for the FastAPI backend (app/api.py). All calls are JSON. Paid calls carry the user's API keys
// as headers (lib/keys.js); nothing else does.
import { keyHeaders } from './keys'

async function req(path, body, headers = {}) {
  const r = await fetch(path, body === undefined ? { headers } : {
    method: 'POST', headers: { 'Content-Type': 'application/json', ...headers }, body: JSON.stringify(body),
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
  convertStart: (name, data) => req('/api/convert', { name, data }, keyHeaders('cadena')),
  convertPoll: (jobId) => req(`/api/convert/${encodeURIComponent(jobId)}`, undefined, keyHeaders('cadena')),
  build: (code, intents) => req('/api/build', { code, intents }),
  analyze: (body) => req('/api/analyze', body),
  fixCosts: (body) => req('/api/fix_costs', body),
  fix: (body) => req('/api/fix', body, keyHeaders('llm')),
  fixAll: (body) => req('/api/fix_all', body, keyHeaders('llm')),
  review: (body) => req('/api/review', body, keyHeaders('llm')),
}
