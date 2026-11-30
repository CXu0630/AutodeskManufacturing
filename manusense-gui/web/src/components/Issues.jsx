// Issue cards (designer and machinist voices), metric strip, before/after table.
import { useState } from 'react'
import { aiCost, kTok, money, usageTitle } from '../lib/format'

const VERDICT = { confirm: ['Shop confirms', 'high'], handle: ['Shop can handle it', 'ok'], discuss: ['Shop wants to discuss', 'info'] }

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

const meas = (iss) => [`${iss.measured.value} ${iss.measured.unit}`, `${iss.limit.value} ${iss.limit.unit}`, iss.limit.source || '']

export function DesignerIssue({ iss, thread, selected, onClick }) {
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
        {v && <span className={`chip ${VERDICT[v][1]}`}>{VERDICT[v][0]}</span>}
        <span className="iss-id">{iss.id}</span>
      </div>
      <h3>{iss.title}</h3>
      <p>{iss.explanation}</p>
      <div className="kv"><span>Yours <b>{m}</b></span><span>Shop limit <b>{lim}</b></span>{iss.code_line && <span>Code <b>line {iss.code_line}</b></span>}</div>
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
        {v ? <span className={`chip ${VERDICT[v][1]}`}>{VERDICT[v][0].replace('Shop', 'You')}</span> : <span className="chip ghost">awaiting you</span>}
        <span className="iss-id">{iss.id}</span>
      </div>
      <h3>{iss.title}</h3>
      <div className="tech">{iss.explanation_machinist}</div>
      <div className="kv">
        <span>Measured <b>{m}</b></span><span>Rule <b>{lim}</b> · {src}</span>
        <span>Faces <b>{iss.face_ids.join(', ') || '—'}</b></span>
        {fx && <span>Proposed <b>{fx.param} = {JSON.stringify(fx.new_value)}</b></span>}
      </div>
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

// Items the validator couldn't settle: the report's user_items list, collapsed to one line. The notice string
// still carries them as "N items ... need a person: a; b", so that exact text is cut out and the rest (shop pick,
// cost model) shown as before. Without the list (an older API), the notice is shown as it comes.
export function ReportNotice({ report }) {
  const [open, setOpen] = useState(false)
  const items = report?.user_items || []
  let text = report?.notice || ''
  if (items.length) {
    const joined = `${items.length} items the validator couldn't settle need a person: ${items.join('; ')}`
    text = text.replace(joined, '').replace(/\s{2,}/g, ' ').trim()
  }
  if (!text && !items.length) return null
  return (
    <div className="notice">
      {text && <div>{text}</div>}
      {items.length > 0 && (
        <div className={text ? 'person-items sep' : 'person-items'}>
          {items.length} item{items.length === 1 ? '' : 's'} need{items.length === 1 ? 's' : ''} a person&apos;s judgment
          <button className="link-btn" onClick={() => setOpen(!open)} aria-expanded={open}>{open ? 'Hide' : 'Show'}</button>
          {open && <ul>{items.map((it, i) => <li key={i}>{it}</li>)}</ul>}
        </div>
      )}
    </div>
  )
}

export function Metrics({ report, base, role, usage }) {
  const s = report?.summary
  if (!s) return null
  const b = base?.summary || {}
  const cells = role === 'designer' ? [
    ['Unit cost', money(s.est_cost_usd), delta(s.est_cost_usd, b.est_cost_usd, { isMoney: true })],
    ['Lead time', <>{s.est_lead_days}<small>days</small></>, delta(s.est_lead_days, b.est_lead_days, { unit: ' d' })],
    ['Issues', <>{s.issue_count}<small>{s.high_count} high</small></>, delta(s.issue_count, b.issue_count)],
    ['Clamps', s.clamps ?? '—', delta(s.clamps, b.clamps)],
    ['AI cost', aiCost(usage) ?? '—', usage
      ? <><div className="d tok">{kTok(usage.input_tokens)} in</div><div className="d tok">{kTok(usage.output_tokens)} out</div></>
      : <div className="d">none yet</div>, usage && usageTitle(usage)],
  ] : [
    ['Clamps', s.clamps ?? '—', <div className="d">milling + drilling</div>],
    ['Cycle time', <>{s.cycle_min ?? '—'}<small>min</small></>, <div className="d">incl. setup</div>],
    ['Tools', <span className="mono" style={{ fontSize: 15 }}>{s.tools.join(' ') || '—'}</span>, <div className="d">tool Ø mm</div>],
    ['Unit cost', money(s.est_cost_usd), <div className="d">cost model · per piece</div>],
  ]
  return (
    <div className="metrics">
      {cells.map(([k, v, d, title]) => <div key={k} title={title || undefined}><div className="label">{k}</div><div className="v">{v}</div>{d}</div>)}
    </div>
  )
}

const diff = (now, was) => (now == null || was == null ? 0 : now - was)

export function CompareTable({ base, now }) {
  const b = base.summary, n = now.summary
  const rows = [
    ['Unit cost', money(b.est_cost_usd), money(n.est_cost_usd), diff(n.est_cost_usd, b.est_cost_usd), true],
    ['Lead time (days)', b.est_lead_days, n.est_lead_days, n.est_lead_days - b.est_lead_days],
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
