// Machinist view: shop profile (drives the checks), incoming part with the designer's intent, reply on each flag.
import { useEffect, useMemo, useState } from 'react'
import { Sec } from './Chrome'
import { BriefSummary } from './CheckScreen'
import { LabelRow } from './IntentPanel'
import { labeledSets, PartHead } from './IntentScreen'
import PartViewer from './PartViewer'
import { lineDiff } from '../lib/diff'
import { issueAt, issueFaceColors, MachinistIssue, Metrics, QuoteBreakdown, ReportNotice, Verdict } from './Issues'

// 'change': makeable if the designer changes something the note names (Dale: "T-slot OK if you add an entry hole").
const VERDICTS = [['confirm', 'Confirm the flag'], ['handle', 'We can handle it'], ['change', 'OK if they change…'], ['discuss', 'Needs discussion']]

// The shop's rates and stock prices: they set the quote whichever profile checks the part. Empty = placeholder.
function Pricing({ d, set, defs }) {
  const p = defs?.pricing || {}
  const num = (v) => (v === '' ? null : Number(v))
  return (
    <>
      <div className="row">
        <div className="field"><span className="label">Machine rate ($/h)</span>
          <input className="input mono" type="number" step={5} placeholder={p.machine_rate_usd_hr} value={d.machine_rate_usd_hr ?? ''}
            onChange={(e) => set({ machine_rate_usd_hr: num(e.target.value) })} /></div>
        <div className="field"><span className="label">Labour rate ($/h)</span>
          <input className="input mono" type="number" step={5} placeholder={p.labour_rate_usd_hr} value={d.labour_rate_usd_hr ?? ''}
            onChange={(e) => set({ labour_rate_usd_hr: num(e.target.value) })} /></div>
      </div>
      <div className="field"><span className="label">Stock price ($/kg)</span>
        <table className="t tools"><tbody>
          {(defs?.materials || []).map((m) => (
            <tr key={m}><td>{m}</td><td><input type="number" step={0.5} placeholder={p.stock_usd_kg?.[m]} value={d.stock_usd_kg?.[m] ?? ''}
              onChange={(e) => set({ stock_usd_kg: { ...d.stock_usd_kg, [m]: num(e.target.value) } })} /></td></tr>
          ))}
        </tbody></table>
        <span className="hint">Machine time is billed at the machine rate; programming, setup, loading and deburring at the labour rate.
          Grey values are placeholders, not a real shop&apos;s.</span>
      </div>
    </>
  )
}

// A shared profile's machines, tools and drills, read-only: what the part is checked against (Dale: hidden before).
function ProfileDetails({ p, machine }) {
  const x = p.details
  if (!x) return null
  const m = x.machines.find((y) => y.name === machine) || x.machines[0]
  return (
    <div className="field"><span className="label">What this profile checks with</span>
      <table className="t tools"><tbody>
        {m && <tr><td>Machine</td><td>{m.name} · {m.config}{m.envelope_mm ? ` · travel ${m.envelope_mm.join(' × ')} mm` : ''}</td></tr>}
        <tr><td>End mills</td><td className="mono">{x.end_mills.map((e) => `Ø${e.d}${e.reach ? `×${e.reach}` : ''}`).join(' ') || '—'}</td></tr>
        <tr><td>Drills</td><td className="mono">{x.drills_mm.length ? x.drills_mm.map((d) => `Ø${d}`).join(' ') : 'none listed'}</td></tr>
        <tr><td>Limits</td><td>{x.overrides ? `${x.overrides} override file(s)` : "the ruleset's own"}</td></tr>
      </tbody></table>
      <span className="hint">End mills as Ø × reach in mm. Edit the profile file to change them.</span>
    </div>
  )
}

// Drill sizes as an editable comma list; committed on blur so typing "6." isn't cut short.
function DrillSizes({ value, onChange }) {
  const [text, setText] = useState(value.join(', '))
  useEffect(() => setText(value.join(', ')), [value.join(',')]) // eslint-disable-line react-hooks/exhaustive-deps
  return <input className="input mono" value={text} onChange={(e) => setText(e.target.value)}
    onBlur={() => onChange([...new Set(text.split(/[,\s]+/).map(Number).filter((x) => x > 0))].sort((a, b) => a - b))} />
}

// What the designer agent changed on this part, so the shop sees AI edits it didn't ask for.
// The numbers an agent change moved: "BOLT_EDGE 3.25 → 3.75", from the code diff (assignments of literals).
export function paramChanges(before, after) {
  if (before == null || after == null) return []
  const vals = (src) => Object.fromEntries([...src.matchAll(/^\s*([A-Za-z_]\w*)\s*=\s*([-\d.]+)\b/gm)].map((m) => [m[1], m[2]]))
  const a = vals(before), b = vals(after)
  return Object.keys(b).filter((k) => k in a && a[k] !== b[k]).map((k) => `${k} ${a[k]} → ${b[k]}`)
}

// What the designer agent changed on this part, so the shop sees AI edits it didn't ask for: the numbers it moved,
// the code diff on request, and any Locked label that moved (round 3, R3-9).
function AiLog({ s }) {
  const [open, setOpen] = useState(null)
  if (!s.aiLog.length) return null
  const last = [...s.aiLog].reverse().find((e) => !e.undone)
  const movedLocks = s.intents.filter((it) => it.strictness === 'locked' && it.match && it.match !== 'same')
  return (
    <div className="panel">
      <Sec no="" title="Changes by the designer agent" aside={`${s.aiLog.length}`} />
      <div className="ai-log">
        {s.aiLog.map((e) => {
          const nums = paramChanges(e.before, e.after)
          return (
            <div key={e.id} className={`e ${e.undone ? 'undone' : ''}`}>
              <div className="h"><b>{e.id}</b><span>{e.card}</span>{e.undone && <span className="chip ghost">undone</span>}</div>
              {nums.length > 0 && <div className="mono" style={{ fontSize: 12.5 }}>{nums.join(' · ')}</div>}
              <div className="hint">{(e.proposal?.changes || []).map((c) => `${c.parameter} ${c.old} → ${c.new}`).join(' · ')
                || e.proposal?.code_edit?.reason || 'code edit'}</div>
              {e === last && movedLocks.length > 0 && (
                <div className="removed"><b>Locked labels moved:</b> {movedLocks.map((it) => `${it.target.type} ${it.target.id} (${it.why || it.property})`).join('; ')}.
                  The designer locked these; ask before making it.</div>
              )}
              {e.before != null && <button className="link-btn" style={{ marginLeft: 0 }} onClick={() => setOpen(open === e.id ? null : e.id)}>
                {open === e.id ? 'Hide the code change' : 'Show the code change'}</button>}
              {open === e.id && <div className="diff">{lineDiff(e.before, e.after).map((x, k) => (
                <div key={k} className={x.t === '-' ? 'del' : x.t === '+' ? 'add' : ''}>{x.t === '…' ? '  …' : `${x.t} ${x.line}`}</div>))}</div>}
            </div>
          )
        })}
      </div>
    </div>
  )
}

function ShopPanel({ s }) {
  const [d, setD] = useState(s.shop)
  const [saved, setSaved] = useState(false)
  useEffect(() => setD(s.shop), [s.shop])
  if (!d) return null
  const set = (patch) => { setD({ ...d, ...patch }); setSaved(false) }
  const defs = s.boot?.shopDefaults
  const limitField = (key, label, step) => (
    <div className="field"><span className="label">{label}</span>
      <input className="input mono" type="number" step={step} placeholder={defs?.limits?.[key]} value={d[key] ?? ''}
        onChange={(e) => set({ [key]: e.target.value === '' ? null : Number(e.target.value) })} /></div>
  )
  const setTool = (i, j, v) => { const tools = d.tools.map((r) => [...r]); tools[i][j] = j >= 2 ? (v === '' ? '' : Number(v)) : v; set({ tools }) }
  // A shared shop profile (../shops/*.yaml) or auto-selection replaces the form's machine and tools.
  const choice = (s.boot?.shops || []).find((p) => p.id === d.profile)
  const pickProfile = (id) => {
    const p = (s.boot?.shops || []).find((x) => x.id === id)
    // The Custom form keeps its own shop and machine name while a shared profile is picked (round 3: they were
    // overwritten), and gets them back when switched back.
    const own = d.profile ? { name: d.custom_name ?? d.name, machine: d.custom_machine ?? d.machine } : { name: d.name, machine: d.machine }
    set(p ? { profile: id, name: p.name, machine: p.machines[0] || 'auto-selected per part', custom_name: own.name, custom_machine: own.machine }
      : { profile: null, name: own.name, machine: own.machine })
  }
  return (
    <div className="panel">
      <Sec no="01" title="Your shop" aside="Designers are checked against this" />
      <div className="field"><span className="label">Shop profile</span>
        <select className="select" value={d.profile || ''} onChange={(e) => pickProfile(e.target.value)}>
          <option value="">Custom (this form)</option>
          {(s.boot?.shops || []).map((p) => <option key={p.id} value={p.id}>{p.kind === 'profile' ? `shops/${p.id}.yaml` : p.name}</option>)}
        </select>
        {choice?.description && <details className="hint" style={{ margin: '6px 0 0' }}><summary>Where its numbers come from</summary>{choice.description}</details>}
      </div>
      {choice ? (
        <>
          <ProfileDetails p={choice} machine={d.machine} />
          {choice.machines.length > 0 && (
            <div className="field"><span className="label">Machine</span>
              <select className="select" value={d.machine} onChange={(e) => set({ machine: e.target.value })}>
                {choice.machines.map((m) => <option key={m}>{m}</option>)}</select></div>
          )}
        </>
      ) : (<>
      <div className="row">
        <div className="field"><span className="label">Shop</span><input className="input" value={d.name} onChange={(e) => set({ name: e.target.value })} /></div>
        <div className="field"><span className="label">Machine</span><input className="input" value={d.machine} onChange={(e) => set({ machine: e.target.value })} /></div>
      </div>
      <div className="row">
        <div className="field"><span className="label">Axes</span>
          <div className="seg full">{[3, 5].map((a) => <button key={a} className={d.axes === a ? 'on' : ''}
            onClick={() => set({ axes: a, machine: /^\d-axis/.test(d.machine) ? (a === 5 ? '5-axis mill' : '3-axis vertical mill') : d.machine })}>{a}-axis</button>)}</div></div>
        <div className="field" />
      </div>
      <div className="field"><span className="label">Machine travel X × Y × Z (mm)</span>
        <div className="env">{[0, 1, 2].map((i) => (
          <input key={i} className="input mono" type="number" value={d.travel_mm?.[i] ?? ''}
            onChange={(e) => { const t = [...(d.travel_mm || [0, 0, 0])]; t[i] = Number(e.target.value); set({ travel_mm: t }) }} />))}</div></div>
      <div className="row">{limitField('min_wall_mm', 'Min wall (mm)', 0.1)}{limitField('min_drill_mm', 'Min drill Ø (mm)', 0.1)}</div>
      <div className="row">{limitField('max_drill_depth_ratio', 'Max drill depth (× Ø)', 1)}<div className="field" /></div>
      <p className="hint" style={{ margin: '-4px 0 12px' }}>Empty limits use the ruleset&apos;s values (grey). Set ones replace them in the checks.</p>
      <div className="field">
        <span className="label">Tool library</span>
        <table className="t tools">
          <colgroup><col style={{ width: '15%' }} /><col style={{ width: '43%' }} /><col style={{ width: '16%' }} /><col style={{ width: '19%' }} /><col style={{ width: '7%' }} /></colgroup>
          <thead><tr><th>Tool</th><th>Type</th><th>Ø mm</th><th>Reach mm</th><th /></tr></thead>
          <tbody>
            {d.tools.map((r, i) => (
              <tr key={i}>
                {r.map((c, j) => <td key={j}><input value={c} onChange={(e) => setTool(i, j, e.target.value)} type={j >= 2 ? 'number' : 'text'} /></td>)}
                <td className="del"><button title="Remove tool" onClick={() => set({ tools: d.tools.filter((_, k) => k !== i) })}>×</button></td>
              </tr>
            ))}
          </tbody>
        </table>
        <button className="btn small ghost" style={{ marginTop: 6, width: 'fit-content' }}
          onClick={() => set({ tools: [...d.tools, [`T0${d.tools.length + 1}`, 'Flat end mill', 4, 16]] })}>+ Add tool</button>
      </div>
      <div className="field"><span className="label">Drill sizes (mm)</span>
        <DrillSizes value={d.drills_mm || []} onChange={(v) => set({ drills_mm: v })} />
        <span className="hint">The quote drills with these and opens out other holes with an end mill; the checks flag holes
          that aren&apos;t a stocked size.</span>
      </div>
      </>)}
      <Pricing d={d} set={set} defs={defs} />
      <button className="btn primary wide" onClick={() => { s.saveShop(d); setSaved(true) }}>Save shop profile</button>
      {saved && <div className="status-line">Saved. The part is re-checked and re-priced against it now.</div>}
    </div>
  )
}

export default function MachinistScreen({ s }) {
  const [sel, setSel] = useState(null)
  const [verdict, setVerdict] = useState('confirm')
  const [note, setNote] = useState('')
  const rep = s.report
  const issues = rep?.issues || []
  const labeled = useMemo(() => labeledSets(s.intents), [s.intents])
  const tax = s.boot?.taxonomy
  const awaiting = issues.filter((i) => !i.shop_verdict).length
  const focus = issues.find((i) => i.id === sel)

  const send = () => {
    if (!focus) return
    s.setVerdict(focus.key, verdict)
    s.postNote(focus.key, 'machinist', note); setNote('')
  }

  return (
    <div className="grid3">
      <ShopPanel s={s} />

      <div>
        <div className="panel">
          <Sec no="02" title="Incoming part" aside={<label className="link-btn" style={{ marginLeft: 0 }}>Open a check file…
            <input type="file" accept=".json" hidden onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ''; if (f) s.openFile(f) }} /></label>} />
          <PartHead label={s.sampleLabel} mesh={s.mesh} from="From the designer" />
          <PartViewer mesh={s.mesh} mode="view" faceColors={issueFaceColors(rep, sel)} labeled={labeled}
            onPick={(t) => { const iss = t && issueAt(rep, t.id); setSel(iss && iss.id !== sel ? iss.id : null) }}
            frameKey={'m' + s.sampleKey} loading={s.building} height={430} />
          <div className="legend">
            <span><i style={{ background: '#D9480F' }} />High</span><span><i style={{ background: '#E8A317' }} />Medium</span>
            <span><i style={{ background: '#2F7D57' }} />You accepted</span><span><i style={{ background: '#A8BFE3' }} />Designer label</span>
          </div>
          <Metrics report={rep} role="machinist" />
          <QuoteBreakdown report={rep} />
          <ReportNotice report={rep} role="machinist" />
        </div>
        <AiLog s={s} />
        <div className="panel">
          <Sec no="" title="Designer intent" aside={`${s.intents.length} label${s.intents.length === 1 ? '' : 's'}`} />
          <BriefSummary brief={s.brief} />
          {s.importNote && <div className="notice" style={{ marginTop: 10 }}>{s.importNote}</div>}
          <div className="labels mini-labels" style={{ marginTop: 10 }}>
            {s.intents.length === 0 && <span className="hint">The designer hasn't locked anything yet.</span>}
            {s.intents.map((it) => <LabelRow key={it.id} it={it} tax={tax} compact />)}
          </div>
        </div>
      </div>

      <div className="panel">
        <Sec no="03" title="Flags to review" aside={`${awaiting} awaiting you`} />
        <Verdict report={rep} />
        {rep && issues.length === 0 && <div className="empty good"><b>Nothing to review</b>This part passes every check in your shop profile.
          {s.aiLog.some((e) => !e.undone) ? ' The designer agent changed it: see "Changes by the designer agent".' : ''}</div>}
        <div className="issues">
          {issues.map((iss) => (
            <MachinistIssue key={iss.id} iss={iss} thread={s.thread[iss.key]} selected={sel === iss.id}
              onClick={() => { setSel(sel === iss.id ? null : iss.id); if (iss.shop_verdict) setVerdict(iss.shop_verdict) }} />
          ))}
        </div>
        {issues.length > 0 && (
          <div style={{ marginTop: 14 }}>
            <div className="field">
              <span className="label">Your call · {focus ? focus.id : 'select a flag'}</span>
              <div className="seg full">{VERDICTS.map(([k, l]) => <button key={k} className={verdict === k ? 'on' : ''} onClick={() => setVerdict(k)}>{l}</button>)}</div>
            </div>
            <div className="field">
              <span className="label">Note to the designer</span>
              <textarea className="textarea" rows={2} value={note} onChange={(e) => setNote(e.target.value)}
                placeholder="e.g. R3 lets us use the 6 mm cutter, half the cycle time." />
            </div>
            <button className="btn primary wide" disabled={!focus} onClick={send}>Send to designer</button>
          </div>
        )}
      </div>
    </div>
  )
}
