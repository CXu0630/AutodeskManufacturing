// Machinist view: shop profile (drives the checks), incoming part with the designer's intent, reply on each flag.
import { useEffect, useMemo, useState } from 'react'
import { Sec } from './Chrome'
import { BriefSummary } from './CheckScreen'
import { LabelRow } from './IntentPanel'
import { labeledSets, PartHead } from './IntentScreen'
import PartViewer from './PartViewer'
import { issueAt, issueFaceColors, MachinistIssue, Metrics } from './Issues'

const VERDICTS = [['confirm', 'Confirm the flag'], ['handle', 'We can handle it'], ['discuss', 'Needs discussion']]
const MATERIALS = ['Aluminum 6061', 'Aluminum 7075', 'Steel 1018', 'Stainless 304', 'Delrin (POM)']

function ShopPanel({ s }) {
  const [d, setD] = useState(s.shop)
  const [saved, setSaved] = useState(false)
  useEffect(() => setD(s.shop), [s.shop])
  if (!d) return null
  const set = (patch) => { setD({ ...d, ...patch }); setSaved(false) }
  const setTool = (i, j, v) => { const tools = d.tools.map((r) => [...r]); tools[i][j] = j >= 2 ? (v === '' ? '' : Number(v)) : v; set({ tools }) }
  const numField = (key, label, step = 0.5) => (
    <div className="field"><span className="label">{label}</span>
      <input className="input mono" type="number" step={step} value={d[key]} onChange={(e) => set({ [key]: Number(e.target.value) })} /></div>
  )
  // A shared shop profile (../shops/*.yaml) or auto-selection replaces the form's machine and tools.
  const choice = (s.boot?.shops || []).find((p) => p.id === d.profile)
  const pickProfile = (id) => {
    const p = (s.boot?.shops || []).find((x) => x.id === id)
    set(p ? { profile: id, name: p.name, machine: p.machines[0] || 'auto-selected per part' } : { profile: null })
  }
  return (
    <div className="panel">
      <Sec no="01" title="Your shop" aside="Designers are checked against this" />
      <div className="field"><span className="label">Shop profile</span>
        <select className="select" value={d.profile || ''} onChange={(e) => pickProfile(e.target.value)}>
          <option value="">Custom (this form)</option>
          {(s.boot?.shops || []).map((p) => <option key={p.id} value={p.id}>{p.kind === 'profile' ? `shops/${p.id}.yaml` : p.name}</option>)}
        </select>
        {choice && <p className="hint" style={{ margin: '6px 0 0' }}>{choice.description}</p>}
      </div>
      {choice ? (
        <>
          {choice.machines.length > 0 && (
            <div className="field"><span className="label">Machine</span>
              <select className="select" value={d.machine} onChange={(e) => set({ machine: e.target.value })}>
                {choice.machines.map((m) => <option key={m}>{m}</option>)}</select></div>
          )}
          <div className="field"><span className="label">Material</span>
            <select className="select" value={d.material} onChange={(e) => set({ material: e.target.value })}>{MATERIALS.map((m) => <option key={m}>{m}</option>)}</select></div>
        </>
      ) : (<>
      <div className="row">
        <div className="field"><span className="label">Shop</span><input className="input" value={d.name} onChange={(e) => set({ name: e.target.value })} /></div>
        <div className="field"><span className="label">Machine</span><input className="input" value={d.machine} onChange={(e) => set({ machine: e.target.value })} /></div>
      </div>
      <div className="row">
        <div className="field"><span className="label">Axes</span>
          <div className="seg full">{[3, 5].map((a) => <button key={a} className={d.axes === a ? 'on' : ''} onClick={() => set({ axes: a })}>{a}-axis</button>)}</div></div>
        <div className="field"><span className="label">Material</span>
          <select className="select" value={d.material} onChange={(e) => set({ material: e.target.value })}>{MATERIALS.map((m) => <option key={m}>{m}</option>)}</select></div>
      </div>
      <div className="row">{numField('min_wall_mm', 'Min wall (mm)')}{numField('min_drill_mm', 'Min drill (mm)', 0.1)}</div>
      <div className="row">{numField('max_drill_depth_ratio', 'Max drill depth (× Ø)', 1)}{numField('rate_usd_hr', 'Rate ($/h)', 5)}</div>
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
      </>)}
      <button className="btn primary wide" onClick={() => { s.saveShop(d); setSaved(true) }}>Save shop profile</button>
      {saved && <div className="status-line">Saved. Designers are now checked against these limits.</div>}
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
    s.setVerdict(focus.check, verdict)
    s.postNote(focus.check, 'machinist', note); setNote('')
  }

  return (
    <div className="grid3">
      <ShopPanel s={s} />

      <div>
        <div className="panel">
          <Sec no="02" title="Incoming part" aside="Click a colored face to see its flag" />
          <PartHead label={s.sampleLabel} mesh={s.mesh} from="From the designer" />
          <PartViewer mesh={s.mesh} mode="view" faceColors={issueFaceColors(rep, sel)} labeled={labeled}
            onPick={(t) => { const iss = t && issueAt(rep, t.id); setSel(iss && iss.id !== sel ? iss.id : null) }}
            frameKey={'m' + s.sampleKey} loading={s.building} height={430} />
          <div className="legend">
            <span><i style={{ background: '#D9480F' }} />High</span><span><i style={{ background: '#E8A317' }} />Medium</span>
            <span><i style={{ background: '#2F7D57' }} />You accepted</span><span><i style={{ background: '#A8BFE3' }} />Designer label</span>
          </div>
          <Metrics report={rep} role="machinist" />
        </div>
        <div className="panel">
          <Sec no="" title="Designer intent" aside={`${s.intents.length} label${s.intents.length === 1 ? '' : 's'}`} />
          <BriefSummary brief={s.brief} />
          <div className="labels mini-labels" style={{ marginTop: 10 }}>
            {s.intents.length === 0 && <span className="hint">The designer hasn't locked anything yet.</span>}
            {s.intents.map((it) => <LabelRow key={it.id} it={it} tax={tax} compact />)}
          </div>
        </div>
      </div>

      <div className="panel">
        <Sec no="03" title="Flags to review" aside={`${awaiting} awaiting you`} />
        {rep && issues.length === 0 && <div className="empty good"><b>Nothing to review</b>This part passes every check in your shop profile.</div>}
        <div className="issues">
          {issues.map((iss) => (
            <MachinistIssue key={iss.id} iss={iss} thread={s.thread[iss.check]} selected={sel === iss.id}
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
