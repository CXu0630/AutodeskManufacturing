// Small display helpers shared by the screens.
export const money = (v) => v == null ? '—' : `$${Number(v).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
export const kTok = (n) => (n >= 1e6 ? `${+(n / 1e6).toFixed(1)}M` : n >= 1000 ? `${+(n / 1000).toFixed(1)}k` : String(n))
const modelName = (m) => (m?.startsWith('gpt') ? m.toUpperCase() : m || 'LLM')
// The cost of one LLM generation (an API usage block): "$0.08", "<$0.01", or null when the model isn't priced.
export const aiCost = (u) => (u?.cost_usd == null ? null : u.cost_usd < 0.01 ? '<$0.01' : money(u.cost_usd))
// "GPT-5 · 6 calls · 12.3k in · 4.5k out · $0.08 to generate"
export const usageLine = (u) => !u ? '' : [modelName(u.model), `${u.calls} call${u.calls === 1 ? '' : 's'}`,
  `${kTok(u.input_tokens)} in`, `${kTok(u.output_tokens)} out`, aiCost(u) ? `${aiCost(u)} to generate` : u.price_note].join(' · ')
// "12.3k in · 4.5k out"
export const tokLine = (u) => `${kTok(u.input_tokens)} in · ${kTok(u.output_tokens)} out`
// Full breakdown for a tooltip; reasoning only when the provider reports it (Claude doesn't).
const full = (n) => Number(n).toLocaleString('en-US')
export const usageTitle = (u) => [
  `Model: ${u.model}`, `Calls: ${u.calls}`, `Input: ${full(u.input_tokens)} tokens`,
  `Cached input: ${full(u.cached_input_tokens)}`, `Output: ${full(u.output_tokens)}`,
  ...(u.reasoning_tokens == null ? [] : [`Reasoning: ${full(u.reasoning_tokens)} (part of output)`]),
  ...(u.price_note ? [`Cost: ${u.price_note}`] : []),
].join('\n')
export const num = (v) => (typeof v === 'number' ? +v.toFixed(3) + '' : String(v))

const AX = ['X', 'Y', 'Z']
function dirWord(v) {
  if (!v) return ''
  const i = v.map(Math.abs).indexOf(Math.max(...v.map(Math.abs)))
  const s = v[i] < 0 ? '−' : '+'
  return Math.abs(v[i]) > 0.99 ? `${s}${AX[i]}` : `(${v.map((x) => x.toFixed(2)).join(', ')})`
}

// "Plane · faces −Y · 848 mm²" etc.
export function describeTarget(t) {
  if (!t) return ''
  const fp = t.fp || {}
  if (t.type === 'face') {
    if (fp.kind === 'PLANE') return `Plane · faces ${dirWord(fp.normal)} · ${Math.round(fp.area)} mm²`
    if (fp.kind === 'CYLINDER') return `Cylinder · R${num(fp.radius)} mm · axis ${dirWord(fp.axis).replace(/[+−]/, '')}`
    return `${fp.kind?.toLowerCase()} · ${Math.round(fp.area)} mm²`
  }
  if (t.type === 'edge') {
    if (fp.kind === 'CIRCLE') return `Arc · R${num(fp.radius)} mm · length ${num(fp.length)} mm`
    return `Line · ${num(fp.length)} mm${fp.dir ? ` along ${dirWord(fp.dir).replace(/[+−]/, '')}` : ''}`
  }
  if (t.type === 'point') return `Point · (${fp.center?.map((c) => num(c)).join(', ')})`
  return ''
}

export const targetName = (t) => (t ? `${t.type[0].toUpperCase() + t.type.slice(1)} ${t.id ?? '?'}` : '')

export function targetKind(t) {
  if (!t) return null
  if (t.type === 'face') return t.fp?.kind === 'CYLINDER' ? 'cylinder' : 'plane'
  return t.type
}
