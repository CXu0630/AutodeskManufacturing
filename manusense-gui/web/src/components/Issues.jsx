// Issue cards (designer and machinist voices), metric strip, before/after table.
import { useState } from 'react'
import { aiCost, kTok, money, usageTitle } from '../lib/format'

const VERDICT = { confirm: ['Shop confirms', 'high'], handle: ['Shop can handle it', 'ok'], change: ['Shop: OK if you change it', 'info'], discuss: ['Shop wants to discuss', 'info'] }
const VERDICT_MINE = { confirm: 'You confirmed', handle: 'You can handle it', change: 'OK if they change it', discuss: 'You want to discuss' }

export const ISSUE_COLORS = { high: '#D9480F', medium: '#E8A317', ok: '#2F7D57' }

export function issueFaceColors(report, selectedId) {
  const out = {}
  for (const iss of report?.issues || []) {
    if (selectedId && iss.id !== selectedId) continue
    const c = iss.shop_verdict === 'handle' ? ISSUE_COLORS.ok : ISSUE_COLORS[iss.severity]
    iss.face_ids.forEach((f) => { if (!out[f]) out[f] = c })
  }
  return out
}

export function issueAt(report, faceId) {
  return (report?.issues || []).find((i) => i.face_ids.includes(faceId))
}

function Thread({ msgs }) {
  if (!msgs?.length) return null
  return (
    <div className="thread">
      {msgs.map((m, i) => (
        <div key={i} className={`msg ${m.role}`}><span className="who">{m.role === 'machinist' ? 'Machinist' : 'Designer'}</span>{m.text}</div>
      ))}
    </div>
  )
}

// Shall/should as the designer reads it, and where the finding is (usability U2, U6).
const STRENGTH = { shall: 'must', should: 'recommended' }
const pt = (p) => `(${p.map((v) => +(+v).toFixed(1)).join(', ')})`
const whereText = (iss) => (!iss.where?.length ? null
  : iss.where.length === 1 ? `at ${pt(iss.where[0])} mm` : `${iss.where.length} places, e.g. ${pt(iss.where[0])} mm`)

function RuleChip({ iss }) {
  return <span className="chip ghost" title={iss.limit?.source || ''}>{iss.check}{iss.strength ? ` · ${STRENGTH[iss.strength] || iss.strength}` : ''}</span>
}

// Other findings on the same faces, folded into the card (usability U3: one problem, one card).
function Related({ items, machinist }) {
  if (!items?.length) return null
  return (
    <div className="related">
      <span className="label">Same feature, also</span>
      {items.map((r) => (
        <div key={r.check + r.title} className="rel">
          <span className={`chip ${r.severity}`}>{r.severity}</span> <b>{r.title}</b>
          <span className="rel-kv"> · yours {r.measured.value} {r.measured.unit} · limit {r.limit.value} {r.limit.unit}{machinist ? ` · ${r.check}` : ''}</span>
          {r.target && <div className="target" title="Worked out from the rule limit and your measurements, not a recommendation: pick what suits the part">To pass this rule: {r.target}</div>}
        </div>
      ))}
    </div>
  )
}

const meas = (iss) => [`${iss.measured.value} ${iss.measured.unit}`, `${iss.limit.value} ${iss.limit.unit}`, iss.limit.source || '']

// fix: {run, disabled, working, why} for the card's own "Ask the agent to fix this" button (absent: no button).
export function DesignerIssue({ iss, thread, selected, onClick, fix }) {
  const v = iss.shop_verdict
  const sev = v === 'handle' ? 'ok' : iss.severity
  const fx = iss.suggested_fix
  const [m, lim] = meas(iss)
  let diff = null
  if (fx?.code_diff) {
    const [o, n] = fx.code_diff.split('\n').map((l) => l.split('=').slice(1).join('=').trim())
    diff = { o, n }
  }
  return (
    <div className={`iss ${sev} ${selected ? 'sel' : ''}`} onClick={onClick}>
      <div className="iss-top">
        <span className={`chip ${iss.severity}`}>{iss.severity}</span>
        <RuleChip iss={iss} />
        {iss.confidence === 'low' && <span className="chip ghost" title="The checker isn't sure: confirm on the model or with the shop">unconfirmed</span>}
        {v && <span className={`chip ${VERDICT[v][1]}`}>{VERDICT[v][0]}</span>}
        <span className="iss-id">{iss.id}</span>
      </div>
      <h3>{iss.title}</h3>
      <p>{iss.explanation}</p>
      <div className="kv"><span>Yours <b>{m}</b></span><span>Shop limit <b>{lim}</b></span>{iss.code_line && <span>Code <b>line {iss.code_line}</b></span>}
        {whereText(iss) && <span>Where <b>{whereText(iss)}</b></span>}</div>
      {iss.target && <div className="target" title="Worked out from the rule limit and your measurements, not a recommendation: pick what suits the part">To pass this rule: {iss.target}</div>}
      <Related items={iss.related} />
      {fx && diff && (
        <div className="fix">
          <span className="label">Fix</span>
          <code>{fx.param} <span className="old">{diff.o}</span><span className="arr">→</span>{diff.n}</code>
          {!fx.blocked_by_intent && <CostImpact v={fx.cost_impact_usd} pending={fx.cost_pending} />}
        </div>
      )}
      {fx?.conflicts?.map((c, i) => (
        <div key={i} className={`conflict ${c.effect}`}>
          {c.effect === 'blocks'
            ? <><b>Blocked by your intent:</b> {c.target} · {c.label} ({c.strictness}). Ask the shop for another way, or relax the label.</>
            : <><b>Trade-off:</b> bends your preference on {c.target} · {c.label}.</>}
          {c.why && <div style={{ opacity: 0.85 }}>“{c.why}”</div>}
        </div>
      ))}
      {/* The agent's button only after the validator agent's review (fix is null before); whole-part cards never. */}
      {!iss.suggested_fix ? <div className="card-fix hint">{iss.fix_hint || 'A whole-part problem: change it in the code by hand.'}</div> : fix && (
        <div className="card-fix">
          <button className="btn small" disabled={fix.disabled} title={fix.why || undefined}
            onClick={(e) => { e.stopPropagation(); fix.run() }}>{fix.working ? 'The agent is working on this…' : 'Ask the agent to fix this'}</button>
          {fix.why && selected && !fix.working && <span className="hint">{fix.why}</span>}
        </div>
      )}
      <Thread msgs={thread} />
    </div>
  )
}

export function MachinistIssue({ iss, thread, selected, onClick }) {
  const v = iss.shop_verdict
  const sev = v === 'handle' ? 'ok' : iss.severity
  const fx = iss.suggested_fix
  const [m, lim, src] = meas(iss)
  return (
    <div className={`iss ${sev} ${selected ? 'sel' : ''}`} onClick={onClick}>
      <div className="iss-top">
        <span className={`chip ${iss.severity}`}>{iss.severity}</span>
        <span className="chip ghost">{iss.check}</span>
        {iss.confidence === 'low' && <span className="chip ghost">unconfirmed</span>}
        {v ? <span className={`chip ${VERDICT[v][1]}`}>{VERDICT_MINE[v]}</span> : <span className="chip ghost">awaiting you</span>}
        <span className="iss-id">{iss.id}</span>
      </div>
      <h3>{iss.title}</h3>
      <div className="tech">{iss.explanation_machinist}</div>
      <div className="kv">
        <span>Measured <b>{m}</b></span><span>Rule <b>{lim}</b> · {src}</span>
        <span>Faces <b>{iss.face_ids.join(', ') || '—'}</b></span>
        {whereText(iss) && <span>Where <b>{whereText(iss)}</b></span>}
        {fx?.param && <span>Proposed <b>{fx.param} = {JSON.stringify(fx.new_value)}</b></span>}
      </div>
      <Related items={iss.related} machinist />
      {fx?.conflicts?.filter((c) => c.effect === 'blocks').map((c, i) => (
        <div key={i} className="conflict blocks"><b>Designer locked</b> {c.target} · {c.label}{c.why ? `: “${c.why}”` : '.'} The proposed fix can't be used; suggest another way.</div>
      ))}
      <Thread msgs={thread} />
    </div>
  )
}

// A fix's change to the unit cost, from the cost model (negative = cheaper).
function CostImpact({ v, pending }) {
  if (pending) return <span className="save" style={{ color: 'var(--ink3)' }}>estimating…</span>
  if (v == null) return null
  if (Math.abs(v) < 0.005) return <span className="save" style={{ color: 'var(--ink3)' }}>no cost change</span>
  return v < 0 ? <span className="save">saves {money(-v)} / unit</span>
    : <span className="save" style={{ color: 'var(--high)' }}>+{money(v)} / unit</span>
}

function delta(now, was, { isMoney, unit = '' } = {}) {
  if (was == null || now == null || now === was) return <div className="d">&nbsp;</div>
  const d = now - was
  const txt = isMoney ? `${d < 0 ? '−' : '+'}${money(Math.abs(d))}` : `${d < 0 ? '−' : '+'}${Math.abs(d)}${unit}`
  return <div className={`d ${d < 0 ? 'good' : 'bad'}`}>{txt}</div>
}

// What the checker can't settle, in plain words (usability U5): questions of design intent or a manual check for the
// designer ("judge"), and gaps in the shop profile for the machinist ("shop"). Measured fails among them are cards.
export function ReportNotice({ report, role = 'designer' }) {
  const [open, setOpen] = useState(false)
  const all = report?.person_items || []
  const judge = all.filter((x) => x.group === 'judge')
  const shop = all.filter((x) => x.group === 'shop')
  const text = report?.notice || ''
  if (!text && !judge.length && !(role === 'machinist' && shop.length)) return null
  return (
    <div className="notice">
      {text && <div>{text}</div>}
      {role === 'machinist' && shop.length > 0 && (
        <div className={text ? 'person-items sep' : 'person-items'}>Your shop profile is missing:
          <ul>{shop.map((x) => <li key={x.text}>{x.text} ({x.rule})</li>)}</ul></div>
      )}
      {judge.length > 0 && (
        <div className={text || (role === 'machinist' && shop.length) ? 'person-items sep' : 'person-items'}>
          {judge.length} thing{judge.length === 1 ? '' : 's'} the checker can&apos;t judge: {role === 'designer' ? 'design intent or a look by eye' : 'worth a look'}
          <button className="link-btn" onClick={() => setOpen(!open)} aria-expanded={open}>{open ? 'Hide' : 'Show'}</button>
          {open && <ul>{judge.map((x) => <li key={x.text}>{x.text} <span className="hint">({x.rule})</span></li>)}</ul>}
        </div>
      )}
    </div>
  )
}

// The overall answer before the cards (usability U1): can it be made as drawn, and what matters first.
export function Verdict({ report }) {
  const open = (report?.issues || []).filter((i) => i.shop_verdict !== 'handle')
  if (!report || !open.length) return null
  const high = open.filter((i) => i.severity === 'high').length
  const rest = open.length - high
  return high ? (
    <div className="verdict bad"><b>Not ready for the shop: {high} must-fix{rest ? `, ${rest} recommended` : ''}</b>
      Fix the HIGH cards first: as drawn, the shop can&apos;t make the part, or not reliably. The others cost time or money but can be made.</div>
  ) : (
    <div className="verdict warn"><b>Makeable: {rest} recommendation{rest === 1 ? '' : 's'}</b>
      The shop can make it as drawn. These changes make it cheaper, faster or less risky.</div>
  )
}

// Features in rev A that the current version no longer has (usability U11: deleting a needed hole was rewarded).
export function RemovedFeatures({ base, now }) {
  const b = base?.feature_counts, n = now?.feature_counts
  if (!b || !n) return null
  const gone = Object.entries(b).map(([k, c]) => [k, c - (n[k] || 0)]).filter(([, d]) => d > 0)
  if (!gone.length) return null
  return <div className="removed"><b>{gone.map(([k, d]) => `${d} ${k}${d > 1 ? 's' : ''}`).join(' and ')} removed since rev A.</b> A part
    gets easier and cheaper when features go: check the part still does its job.</div>
}

// Cards in rev A that are gone now: what the changes fixed (usability: "nothing says which issue was fixed").
const cardId = (i) => (i.key || '').split('|').slice(0, 2).join('|')
export function FixedSince({ base, now }) {
  if (!base || !now) return null
  const left = {}   // cards per rule and title now: two holes of one rule are two cards
  now.issues.forEach((i) => { left[cardId(i)] = (left[cardId(i)] || 0) + 1 })
  const fixed = base.issues.filter((i) => !(left[cardId(i)]-- > 0))
  if (!fixed.length) return null
  return <div className="hint" style={{ marginTop: 10 }}><b>Fixed since rev A:</b> {fixed.map((i) => i.title).join(' · ')}</div>
}

const TIPS = {
  Issues: 'Open cards: HIGH must be fixed before the shop can make it; MEDIUM makes it cheaper or safer.',
  Clamps: 'Times the part is clamped facing a new direction. Each one adds setup time and cost.',
  Setups: 'Times the part is clamped facing a new direction. Each one adds setup time and cost.',
  Cutting: 'Machine time per piece, without setup.',
  Tools: 'Cutter diameters the price assumes.',
  'AI run cost': 'What the last AI run cost on your API key. Not part of the part price.',
}

export function Metrics({ report, base, role, usage }) {
  const s = report?.summary
  if (!s) return null
  const b = base?.summary || {}
  const qty = s.quote?.quantity
  const price = ['Price each', money(s.est_cost_usd), role === 'designer'
    ? delta(s.est_cost_usd, b.est_cost_usd, { isMoney: true }) : <div className="d">for {qty ?? '—'} · shop quote</div>,
    s.quote ? `Shop quote for ${qty}: ${money(s.quote.job_total_usd)} in total. See the breakdown below.` : 'No price: see the notice'] 
  const cells = role === 'designer' ? [
    price,
    ['Issues', <>{s.issue_count}<small>{s.high_count} high</small></>, delta(s.issue_count, b.issue_count)],
    ['Clamps', s.clamps ?? '—', delta(s.clamps, b.clamps)],
    ['AI run cost', aiCost(usage) ?? '—', usage
      ? <><div className="d tok">{kTok(usage.input_tokens)} in</div><div className="d tok">{kTok(usage.output_tokens)} out</div></>
      : <div className="d">none yet</div>, usage && usageTitle(usage)],
  ] : [
    ['Setups', s.clamps ?? '—', <div className="d">clamps</div>],
    ['Cutting', <>{s.cycle_min ?? '—'}<small>min</small></>, <div className="d">per piece</div>],
    ['Tools', <span className="mono tools-v">{s.tools.join(' ') || '—'}</span>, <div className="d">tool Ø mm</div>],
    price,
  ]
  return (
    <div className="metrics">
      {cells.map(([k, v, d, title]) => <div key={k} title={title || TIPS[k]}><div className="label">{k}</div><div className="v">{v}</div>{d}</div>)}
    </div>
  )
}

// "roughing Ø40 · corners Ø3 · drills Ø3.4, Ø5.5 · opening out Ø3": the shop's tools the quote assumed.
function toolingText(t) {
  const set = (k) => [...new Set(t.map((x) => x[k]).filter(Boolean))].sort((a, b) => a - b).map((d) => `Ø${d}`).join(', ')
  return [['roughing', 'rough'], ['corners', 'finish'], ['drills', 'drill'], ['opening out', 'open_out']]
    .filter(([, k]) => set(k)).map(([l, k]) => `${l} ${set(k)}`).join(' · ')
}

// The shop quote behind "Price each": per job, per piece, what it leaves out, and what it couldn't price.
export function QuoteBreakdown({ report }) {
  const [open, setOpen] = useState(false)
  const q = report?.summary?.quote
  if (!q) return null
  const rows = [...Object.entries(q.per_job_usd).map(([k, v]) => [`${k[0].toUpperCase() + k.slice(1)} · per job`, v / q.quantity, v]),
    ...Object.entries(q.per_piece_breakdown_usd).map(([k, v]) => [k[0].toUpperCase() + k.slice(1), v, v * q.quantity])]
  return (
    <div className="quote">
      {money(q.per_piece_usd)} each for {q.quantity} in {q.material}, {money(q.job_total_usd)} in total
      <button className="link-btn" onClick={() => setOpen(!open)} aria-expanded={open}>{open ? 'Hide breakdown' : 'Breakdown'}</button>
      {q.tooling?.length > 0 && <div className="ex">Tools: {toolingText(q.tooling)}</div>}
      {q.not_priced.length > 0 && <div className="np">Not in this price: {q.not_priced.join('; ')}</div>}
      {open && (
        <>
          <table><tbody>
            <tr><td /><td className="n">each</td><td className="n">job of {q.quantity}</td></tr>
            {rows.map(([k, each, job]) => <tr key={k}><td>{k}</td><td className="n">{money(each)}</td><td className="n">{money(job)}</td></tr>)}
            <tr className="sum"><td>Total</td><td className="n">{money(q.per_piece_usd)}</td><td className="n">{money(q.job_total_usd)}</td></tr>
          </tbody></table>
          <div className="ex">Stock {q.stock_mm.join(' × ')} mm, {q.stock_kg} kg. Programming {q.times_min.programming} min and setup {q.times_min.setup} min
            are paid once per job; cutting {q.times_min.machine_per_piece} min, loading and deburring per piece. Rates: the machinist&apos;s, else placeholders
            from the FabriCAD profile. Not included: {q.excludes.join('; ')}.</div>
        </>
      )}
    </div>
  )
}

const diff = (now, was) => (now == null || was == null ? 0 : now - was)

export function CompareTable({ base, now }) {
  const b = base.summary, n = now.summary
  const rows = [
    ['Price each', money(b.est_cost_usd), money(n.est_cost_usd), diff(n.est_cost_usd, b.est_cost_usd), true],
    ['Open issues', b.issue_count, n.issue_count, n.issue_count - b.issue_count],
    ['Clamps', b.clamps ?? '—', n.clamps ?? '—', diff(n.clamps, b.clamps)],
  ]
  return (
    <table className="t">
      <thead><tr><th>Metric</th><th>Rev A</th><th>Current</th><th>Change</th></tr></thead>
      <tbody>
        {rows.map(([k, bv, nv, d, isM]) => (
          <tr key={k}><td>{k}</td><td className="n">{bv}</td><td className="n">{nv}</td>
            <td className={`n ${d < 0 ? 'good' : d > 0 ? 'bad' : ''}`}>{d === 0 ? '—' : `${d < 0 ? '−' : '+'}${isM ? money(Math.abs(d)) : Math.abs(d)}`}</td></tr>
        ))}
      </tbody>
    </table>
  )
}
