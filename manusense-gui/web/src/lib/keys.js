// API keys typed into "API keys" (top bar). Kept in this browser only: for this tab (sessionStorage), or on this
// computer (localStorage) when "Remember" is ticked. Sent only on the paid calls, as headers to this app's server,
// which uses them for that request and keeps nothing (app/backend/keys.py). Never in exports or the saved work.
const NAME = 'manusense.keys'
const EMPTY = { provider: '', llm: '', cadena: '', remember: false }

function read(store) {
  try { return JSON.parse(store.getItem(NAME) || 'null') } catch { return null }
}

export function loadKeys() {
  return { ...EMPTY, ...(read(localStorage) || read(sessionStorage) || {}) }
}

export function saveKeys(k) {
  const v = { ...EMPTY, ...k, llm: k.llm.trim(), cadena: k.cadena.trim() }
  try {
    localStorage.removeItem(NAME); sessionStorage.removeItem(NAME)
    if (v.llm || v.cadena || v.provider) (v.remember ? localStorage : sessionStorage).setItem(NAME, JSON.stringify(v))
  } catch { /* storage blocked: the keys last until the page reloads */ }
  current = v
  return v
}

let current = loadKeys()

// Headers for a paid call: 'llm' (fixes, review) or 'cadena' (file conversion).
export function keyHeaders(kind) {
  const h = {}
  if (kind === 'llm') {
    if (current.provider) h['X-LLM-Provider'] = current.provider
    if (current.llm) h['X-LLM-Key'] = current.llm
  }
  if (kind === 'cadena' && current.cadena) h['X-Cadena-Key'] = current.cadena
  return h
}
