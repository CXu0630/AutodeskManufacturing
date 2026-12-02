// Download the current check as JSON (everything, for tools) or Markdown (for people and suppliers).
import { money } from './format'

function save(name, text, type) {
  const url = URL.createObjectURL(new Blob([text], { type }))
  const a = Object.assign(document.createElement('a'), { href: url, download: name })
  document.body.appendChild(a); a.click(); a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

const slug = (s) => (s || 'part').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '')

// The part's settings without the part: brief, labels (with geometric fingerprints) and shop form, to import on
// another revision or a similar part (components/ImportSettings.jsx). No code, report or keys.
export function exportSettings(s) {
  const data = { schema: 'manusense-settings/1', part: s.sampleLabel, exported: new Date().toISOString(),
    brief: s.brief, intents: s.intents, shop: s.shop }
  save(`${slug(s.sampleLabel)}-settings.json`, JSON.stringify(data, null, 2), 'application/json')
}

export function exportReport(s, fmt) {
  const rep = s.report
  if (!rep) return
  const name = `${slug(s.sampleLabel)}-manusense`
  const data = {
    part: s.sampleLabel, exported: new Date().toISOString(), shop: s.shop, brief: s.brief, intents: s.intents,
    code: s.builtCode, rev_a_code: s.originalCode, report: rep, verdicts: s.verdicts, notes: s.thread,
    ai_changes: s.aiLog.map(({ before, ...e }) => e),
  }
  if (fmt === 'json') return save(`${name}.json`, JSON.stringify(data, null, 2), 'application/json')
  const q = rep.summary?.quote
  const lines = [
    `# ${s.sampleLabel}: manufacturability check`, '',
    `Exported ${data.exported.slice(0, 16).replace('T', ' ')} UTC from Manu-Sense. Shop: ${s.shop?.name} · ${s.shop?.machine}. `
      + `Material: ${s.brief.material}. Quantity: ${s.brief.quantity}. Size: ${rep.bbox_mm?.join(' × ')} mm.`, '',
    `**Verdict:** ${rep.issues.length ? `${rep.summary.issue_count} open issue(s), ${rep.summary.high_count} high` : 'no issues against this shop profile'}`
      + (rep.verdict ? ` (validator: ${rep.verdict})` : ''), '',
  ]
  if (q) {
    lines.push('## Price', '', `${money(q.per_piece_usd)} per piece for ${q.quantity} (${money(q.job_total_usd)} total), ${q.clamps ?? rep.summary.clamps} setup(s).`, '',
      '| Item | USD |', '| --- | --- |',
      ...Object.entries(q.per_job_usd).map(([k, v]) => `| ${k} (per job) | ${money(v)} |`),
      ...Object.entries(q.per_piece_breakdown_usd).map(([k, v]) => `| ${k} (per piece) | ${money(v)} |`), '',
      `Not included: ${q.excludes.join('; ')}.`, ...(q.not_priced.length ? ['', `Not priced: ${q.not_priced.join('; ')}.`] : []), '')
  }
  lines.push('## Issues', '')
  if (!rep.issues.length) lines.push('None.', '')
  for (const i of rep.issues) {
    const v = s.verdicts[i.key]
    lines.push(`### ${i.severity.toUpperCase()} · ${i.title}`, '',
      `${i.explanation}`, '',
      `Measured ${i.measured.value} ${i.measured.unit} · limit ${i.limit.value} ${i.limit.unit} · ${i.limit.source}`
        + (i.face_ids.length ? ` · faces ${i.face_ids.join(', ')}` : '') + (v ? ` · shop: ${v}` : ''), '',
      ...(i.target ? [`To pass this rule: ${i.target}`, ''] : []),
      ...(i.related || []).map((r) => `- Also on this feature: ${r.severity.toUpperCase()} ${r.title} (${r.check}): ${r.measured.value} ${r.measured.unit} vs ${r.limit.value} ${r.limit.unit}${r.target ? `; change to ${r.target}` : ''}`),
      ...((i.related || []).length ? [''] : []))
    for (const m of s.thread[i.key] || []) lines.push(`> **${m.role}:** ${m.text}`, '')
  }
  if (s.intents.length) {
    lines.push('## Design intent', '')
    for (const it of s.intents) lines.push(`- ${it.target.type} ${it.target.id}: ${it.property} (${it.strictness}${it.tolerance ? ` ±${it.tolerance} mm` : ''})${it.why ? `: ${it.why}` : ''}`)
    lines.push('')
  }
  if (s.aiLog.length) {
    lines.push('## Changes by the designer agent', '')
    for (const e of s.aiLog) lines.push(`- ${e.id} ${e.card}${e.undone ? ' (undone)' : ''}: ${(e.proposal?.changes || []).map((c) => `${c.parameter} ${c.old} → ${c.new}`).join(', ') || e.proposal?.code_edit?.reason || 'code edit'}`)
    lines.push('')
  }
  if (rep.user_items?.length) lines.push('## Needs a person', '', ...rep.user_items.map((u) => `- ${u}`), '')
  lines.push('## Code checked', '', '```python', s.builtCode.trimEnd(), '```', '')
  save(`${name}.md`, lines.join('\n'), 'text/markdown')
}
