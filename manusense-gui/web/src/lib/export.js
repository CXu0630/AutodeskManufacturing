// Download the current check as JSON (everything, for tools) or Markdown (for people and suppliers).
import { describeTarget, money } from './format'
import { lineDiff } from './diff'
import { propLabel, strictLabel } from '../components/IntentPanel'
import { paramChanges } from '../components/MachinistScreen'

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
  const tax = s.boot?.taxonomy
  const open = rep.issues.filter((i) => i.shop_verdict !== 'handle')
  const high = open.filter((i) => i.severity === 'high').length
  const verdict = !open.length ? (rep.verdict ? 'Ready for the shop: no issues against this shop profile' : 'Not checked')
    : high ? `Not ready for the shop: ${high} must-fix, ${open.length - high} recommended`
      : `Makeable: ${open.length} recommendation${open.length === 1 ? '' : 's'}`
  const pt = (p) => `(${p.map((v) => +(+v).toFixed(1) + 0).join(', ')})`
  const where = (i) => (i.where?.length ? (i.where.length === 1 ? ` at ${pt(i.where[0])} mm` : ` in ${i.where.length} places, e.g. ${pt(i.where[0])} mm`) : '')
  const lines = [
    `# ${s.sampleLabel}: manufacturability check`, '',
    `Exported ${data.exported.slice(0, 16).replace('T', ' ')} UTC from Manu-Sense. Shop: ${s.shop?.name} · ${s.shop?.machine}. `
      + `Material: ${s.brief.material}. Quantity: ${s.brief.quantity}. Size: ${rep.bbox_mm?.join(' × ')} mm.`, '',
    `**Verdict:** ${verdict}.`, '',
    rep.reviewed ? `Reviewed by the validator agent (${rep.reviewed_at || 'time not recorded'}).`
      : 'Automatic checks only: not reviewed by the validator agent.', '',
  ]
  if (q) {
    lines.push('## Price', '', `${money(q.per_piece_usd)} per piece for ${q.quantity} (${money(q.job_total_usd)} total), ${q.clamps ?? rep.summary.clamps} setup(s).`, '',
      '| Item | USD |', '| --- | --- |',
      ...Object.entries(q.per_job_usd).map(([k, v]) => `| ${k} (per job) | ${money(v)} |`),
      ...Object.entries(q.per_piece_breakdown_usd).map(([k, v]) => `| ${k} (per piece) | ${money(v)} |`), '',
      ...(q.tooling?.length ? [`Tools assumed: ${[['roughing', 'rough'], ['corners', 'finish'], ['drills', 'drill'], ['opening out', 'open_out']]
        .map(([l, k]) => [l, [...new Set(q.tooling.map((x) => x[k]).filter(Boolean))].sort((a, b) => a - b)]).filter(([, v]) => v.length)
        .map(([l, v]) => `${l} ${v.map((d) => `Ø${d}`).join(', ')}`).join('; ')}.`, ''] : []),
      `Not included: ${q.excludes.join('; ')}.`, ...(q.not_priced.length ? ['', `Not priced: ${q.not_priced.join('; ')}.`] : []), '')
  }
  lines.push('## Issues', '')
  if (!rep.issues.length) lines.push('None.', '')
  for (const i of rep.issues) {
    const v = s.verdicts[i.key]
    lines.push(`### ${i.id} · ${i.severity.toUpperCase()} · ${i.title}`, '',
      `${i.explanation}`, '',
      `${i.check}${i.strength ? ` (${i.strength === 'shall' ? 'must' : 'recommended'})` : ''}${where(i)}: measured ${i.measured.value} ${i.measured.unit}, limit ${i.limit.value} ${i.limit.unit}`
        + (v ? `. Shop: ${v}` : '') + '.', '',
      ...(i.target ? [`To pass this rule: ${i.target}.`, ''] : []),
      ...(i.related || []).map((r) => `- Same feature, also: ${r.severity.toUpperCase()} ${r.title} (${r.check}): ${r.measured.value} ${r.measured.unit} vs ${r.limit.value} ${r.limit.unit}${r.target ? `; to pass: ${r.target}` : ''}`),
      ...((i.related || []).length ? [''] : []))
    for (const m of s.thread[i.key] || []) lines.push(`> **${m.role}:** ${m.text}`, '')
  }
  if (s.intents.length || s.importNote) {
    lines.push('## Design intent', '')
    for (const it of s.intents) {
      lines.push(`- **${propLabel(tax, it)}** (${strictLabel(tax, it.strictness)}${it.strictness === 'tolerance' && it.tolerance !== '' ? ` ±${it.tolerance} mm` : ''})`
        + ` on ${describeTarget(it.target)}${it.target.fp?.center ? ` at ${pt(it.target.fp.center)} mm` : ''}`
        + `${it.match && it.match !== 'same' ? ` [${it.match} since it was labelled]` : ''}${it.why ? `: ${it.why}` : ''}`)
    }
    if (s.importNote) lines.push('', s.importNote)
    lines.push('', 'Labels are passed to the shop and the designer agent; the checker does not enforce them yet.', '')
  }
  if (s.aiLog.length) {
    lines.push('## Changes by the designer agent', '')
    for (const e of s.aiLog) {
      const nums = paramChanges(e.before, e.after)
      lines.push(`- ${e.id} ${e.card}${e.undone ? ' (undone)' : ''}: ${nums.join(', ') || (e.proposal?.changes || []).map((c) => `${c.parameter} ${c.old} → ${c.new}`).join(', ') || e.proposal?.code_edit?.reason || 'code edit'}`)
      if (e.before != null && !e.undone) {
        lines.push('', '  ```diff', ...lineDiff(e.before, e.after).map((x) => `  ${x.t === '…' ? ' …' : `${x.t}${x.line}`}`), '  ```', '')
      }
    }
    lines.push('')
  }
  const judge = (rep.person_items || []).filter((x) => x.group === 'judge')
  const shopGaps = (rep.person_items || []).filter((x) => x.group === 'shop')
  if (judge.length) lines.push('## Things the checker can\'t judge', '', ...judge.map((x) => `- ${x.text} (${x.rule})`), '')
  if (shopGaps.length) lines.push('## Missing from the shop profile', '', ...shopGaps.map((x) => `- ${x.text} (${x.rule})`), '')
  lines.push('## Code checked', '', '```python', s.builtCode.trimEnd(), '```', '')
  save(`${name}.md`, lines.join('\n'), 'text/markdown')
}
