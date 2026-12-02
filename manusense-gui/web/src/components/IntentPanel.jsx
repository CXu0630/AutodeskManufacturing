// Right-hand panel of the design-intent screen: label the selection, and the whole-part brief.
import { useEffect, useMemo, useState } from 'react'
import { Sec } from './Chrome'
import { describeTarget, targetKind, targetName } from '../lib/format'
import { exportSettings } from '../lib/export'
import ImportSettings from './ImportSettings'

const EMPTY_FORM = { editingId: null, property: null, strictness: 'locked', tolerance: '', extra: {}, why: '' }

export function propLabel(tax, it) {
  const p = (tax?.properties[targetKind(it.target)] || []).find((x) => x.id === it.property)
  return p?.label || it.property
}
export function strictLabel(tax, id) { return tax?.strictness.find((s) => s.id === id)?.label || id }

export function LabelRow({ it, tax, active, onClick, onRemove, compact }) {
  const extraVal = it.extra && Object.values(it.extra).filter((v) => v !== '' && v != null)[0]
  return (
    <div className={`lab ${active ? 'on' : ''}`} onClick={onClick}>
      <div className="body">
        <div className="l1">
          <b>{propLabel(tax, it)}</b>
          {extraVal != null && <span className="tgt">· {String(extraVal)}{it.property === 'corner_round_limit' ? ' mm' : ''}</span>}
          <span className={`chip ${it.strictness}`}>{strictLabel(tax, it.strictness)}{it.strictness === 'tolerance' && it.tolerance !== '' ? ` ${it.tolerance} mm` : ''}</span>
        </div>
        <div className="tgt">
          {targetName(it.target)} · {describeTarget(it.target)}
          {it.match && it.match !== 'same' && <> · <span className={`match ${it.match}`}>{it.match === 'lost' ? 'lost after rebuild' : `re-attached (${it.match})`}</span></>}
        </div>
        {!compact && it.why && <div className="why">“{it.why}”</div>}
        {compact && it.why && <div className="why">{it.why}</div>}
      </div>
      {onRemove && <button className="x" title="Remove label" onClick={(e) => { e.stopPropagation(); onRemove() }}>×</button>}
    </div>
  )
}

// toTarget: {type, id} -> the full target ({type, id, fp, faces}) from the current mesh.
function LabelForm({ s, selection, target, more = [], onDone }) {
  const tax = s.boot?.taxonomy
  const kind = targetKind(target)
  const props = tax?.properties[kind] || []
  const existing = s.intents.filter((it) => it.target.type === selection.type && it.target.id === selection.id)
  const [f, setF] = useState(EMPTY_FORM)
  useEffect(() => setF(EMPTY_FORM), [selection.type, selection.id])
  const prop = props.find((p) => p.id === f.property)
  const set = (patch) => setF((x) => ({ ...x, ...patch }))

  const save = () => {
    const draft = { target: { ...target }, property: f.property, strictness: f.strictness,
      tolerance: f.strictness === 'tolerance' ? f.tolerance : '', extra: f.extra, why: f.why.trim() }
    if (f.editingId) s.updateIntent(f.editingId, draft)
    else [target, ...more].forEach((t) => s.addIntent({ ...draft, target: { ...t } }))   // one label per selected item
    setF(EMPTY_FORM); onDone?.()
  }
  const edit = (it) => setF({ editingId: it.id, property: it.property, strictness: it.strictness,
    tolerance: it.tolerance ?? '', extra: it.extra || {}, why: it.why || '' })

  return (
    <>
      <div className="sel-head">
        <div className="what">{targetName(target)}{more.length ? ` + ${more.length} more` : ''}</div>
        <div className="geo">{describeTarget(target)}{more.length ? ` · the label goes on all ${more.length + 1}` : ''}</div>
      </div>

      {existing.length > 0 && (
        <div className="field">
          <span className="label">Already on this {selection.type}</span>
          <div className="labels">
            {existing.map((it) => <LabelRow key={it.id} it={it} tax={tax} active={f.editingId === it.id}
              onClick={() => edit(it)} onRemove={() => { s.removeIntent(it.id); if (f.editingId === it.id) setF(EMPTY_FORM) }} />)}
          </div>
        </div>
      )}

      <span className="label">{f.editingId ? `Edit label ${f.editingId}` : 'What must hold'}</span>
      <div className="opts" style={{ marginTop: 6 }}>
        {props.map((p) => (
          <button key={p.id} className={`opt ${f.property === p.id ? 'on' : ''}`} onClick={() => set({ property: p.id, extra: {} })}>
            <span className="dot" />
            <span><div className="t">{p.label}</div><div className="h">{p.hint}</div></span>
            <span className="tag">{p.geometric ? <span className="chip ghost" title="The checker can measure this. It isn't enforced yet: check the part after a change">measurable</span> : <span className="chip ghost" title="Passed to the machinist and the agent as text">note only</span>}</span>
          </button>
        ))}
      </div>

      {prop?.extra && (
        <div className="field">
          <span className="label">{prop.extra.label}</span>
          {prop.extra.number
            ? <input className="input" type="number" step="0.5" min="0" value={f.extra[prop.extra.key] ?? ''}
                onChange={(e) => set({ extra: { [prop.extra.key]: e.target.value === '' ? '' : Number(e.target.value) } })} />
            : <select className="select" value={f.extra[prop.extra.key] ?? ''} onChange={(e) => set({ extra: { [prop.extra.key]: e.target.value } })}>
                <option value="">Choose…</option>
                {prop.extra.options.map((o) => <option key={o}>{o}</option>)}
              </select>}
        </div>
      )}

      <div className="field">
        <span className="label">How strict</span>
        <div className="seg full">
          {tax?.strictness.map((x) => (
            <button key={x.id} className={f.strictness === x.id ? 'on' : ''} title={x.hint} onClick={() => set({ strictness: x.id })}>{x.label}</button>
          ))}
        </div>
        <span className="hint">{tax?.strictness.find((x) => x.id === f.strictness)?.hint}</span>
      </div>
      {f.strictness === 'tolerance' && (
        <div className="field">
          <span className="label">Allowed change (± mm)</span>
          <input className="input" type="number" step="0.1" min="0" value={f.tolerance} onChange={(e) => set({ tolerance: e.target.value === '' ? '' : Number(e.target.value) })} />
        </div>
      )}
      <div className="field">
        <span className="label">Why · the machinist and the agent read this</span>
        <textarea className="textarea" rows={2} value={f.why} placeholder="e.g. Mates with the sensor housing; the board needs this clearance."
          onChange={(e) => set({ why: e.target.value })} />
      </div>
      <div className="row">
        <button className="btn primary" disabled={!f.property} onClick={save}>{f.editingId ? 'Update label' : 'Add label'}</button>
        {f.editingId && <button className="btn" onClick={() => setF(EMPTY_FORM)}>Cancel</button>}
      </div>
    </>
  )
}

function Brief({ s }) {
  const b = s.brief
  const set = (patch) => s.setBrief({ ...b, ...patch })
  const move = (i, d) => { const p = [...b.priorities]; [p[i], p[i + d]] = [p[i + d], p[i]]; set({ priorities: p }) }
  return (
    <>
      <div className="field">
        <span className="label">What is the part for</span>
        <textarea className="textarea" rows={2} value={b.purpose} placeholder="e.g. Holds a sensor board inside a drone arm; lightly loaded."
          onChange={(e) => set({ purpose: e.target.value })} />
      </div>
      <div className="field">
        <span className="label">What it mates with</span>
        <input className="input" value={b.mates} placeholder="e.g. Sensor housing (2× M5 bolts), PCB 58 × 38 mm" onChange={(e) => set({ mates: e.target.value })} />
      </div>
      <div className="row">
        <div className="field"><span className="label">Quantity</span>
          <input className="input" type="number" min="1" value={b.quantity} onChange={(e) => set({ quantity: Math.max(1, Number(e.target.value) || 1) })} /></div>
        <div className="field"><span className="label">Material</span>
          <select className="select" value={b.material} onChange={(e) => set({ material: e.target.value })}>
            {['Aluminum 6061', 'Aluminum 7075', 'Steel 1018', 'Stainless 304', 'Delrin (POM)'].map((m) => <option key={m}>{m}</option>)}
          </select></div>
      </div>
      <label className="check" style={{ marginBottom: 14 }}>
        <input type="checkbox" checked={b.materialLocked} onChange={(e) => set({ materialLocked: e.target.checked })} />
        Material can't change
      </label>
      <div className="field">
        <span className="label">Maximum size, X × Y × Z (mm)</span>
        <div className="env">
          {[0, 1, 2].map((i) => (
            <input key={i} className="input mono" type="number" value={b.envelope?.[i] ?? ''}
              onChange={(e) => { const env = [...(b.envelope || [0, 0, 0])]; env[i] = Number(e.target.value); set({ envelope: env }) }} />
          ))}
        </div>
        <span className="hint">Starts at the current size. Fixes may not grow the part beyond it.</span>
      </div>
      <div className="field">
        <span className="label">Priorities · most important first</span>
        <div className="prio">
          {b.priorities.map((p, i) => (
            <div className="p" key={p}><span className="n">{i + 1}</span>{p}
              <span className="mv"><button disabled={i === 0} onClick={() => move(i, -1)}>↑</button>
                <button disabled={i === b.priorities.length - 1} onClick={() => move(i, 1)}>↓</button></span>
            </div>
          ))}
        </div>
      </div>
    </>
  )
}

export default function IntentPanel({ s, selection, also = [], setSelection, onContinue }) {
  const [tab, setTab] = useState('label')
  const [importing, setImporting] = useState(false)   // true, or a dropped file
  const [drag, setDrag] = useState(false)
  // A settings file dropped anywhere on this panel opens Import settings with it; a part file opens as the part.
  const onDrop = (e) => {
    e.preventDefault(); setDrag(false)
    const f = e.dataTransfer.files?.[0]
    if (!f || s.building) return
    if (/\.json$/i.test(f.name)) { if (s.mesh) setImporting(f) } else s.openFile(f)   // a part file: open it as the part
  }
  const tax = s.boot?.taxonomy
  const target = useMemo(() => {
    if (!selection || !s.mesh) return null
    const pool = { face: s.mesh.faces, edge: s.mesh.edges, point: s.mesh.vertices }[selection.type]
    const ent = pool?.find((x) => x.id === selection.id)
    return ent ? { type: selection.type, id: ent.id, fp: ent.fp, faces: ent.faces } : null
  }, [selection, s.mesh])
  const more = useMemo(() => {
    if (!s.mesh) return []
    return also.map((t) => {
      const ent = { face: s.mesh.faces, edge: s.mesh.edges, point: s.mesh.vertices }[t.type]?.find((x) => x.id === t.id)
      return ent && { type: t.type, id: ent.id, fp: ent.fp, faces: ent.faces }
    }).filter(Boolean)
  }, [also, s.mesh])
  useEffect(() => { if (selection) setTab('label') }, [selection])
  const lost = s.intents.filter((i) => i.match === 'lost').length
  const briefDone = s.brief.purpose.trim().length > 0

  return (
    <div className={`panel sticky ${drag ? 'drop' : ''}`} onDragLeave={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) setDrag(false) }}
      onDragOver={(e) => { if ([...e.dataTransfer.items].some((i) => i.kind === 'file')) { e.preventDefault(); setDrag(true) } }} onDrop={onDrop}>
      <Sec no="03" title="Design intent" aside={`${s.intents.length} label${s.intents.length === 1 ? '' : 's'}`} />
      <div className="settings-bar">
        <button className="btn" disabled={!s.mesh || s.building} onClick={() => setImporting(true)}
          title="Bring in a brief, labels and shop settings from another revision or part">↓ Import settings…</button>
        <button className="btn" disabled={!s.mesh} onClick={() => exportSettings(s)}
          title="Save this part's brief, labels and shop settings to reuse on another revision">↑ Export settings</button>
        <span className="hint">Brief, labels and shop, from or for another revision. Or drop a settings file on this panel.</span>
      </div>
      {importing && <ImportSettings s={s} file={importing instanceof File ? importing : null} onClose={() => setImporting(false)} />}
      <div className="tabs">
        <button className={tab === 'label' ? 'on' : ''} onClick={() => setTab('label')}>Label geometry<span className="count">{s.intents.length}</span></button>
        <button className={tab === 'brief' ? 'on' : ''} onClick={() => setTab('brief')}>Whole part<span className="count">{briefDone ? '✓' : '—'}</span></button>
      </div>

      {tab === 'label' && (
        <>
          {target
            ? <LabelForm s={s} selection={selection} target={target} more={more} />
            : <div className="empty"><b>Select something on the model</b>Pick a face, edge or point, then say what must not change and why.
                Use the Face / Edge / Point switch above the model.</div>}
          <div style={{ marginTop: 18 }}>
            <span className="label">All labels</span>
            {lost > 0 && <div className="notice" style={{ marginTop: 6, borderLeftColor: 'var(--high)', background: 'var(--high-bg)', color: 'var(--high)' }}>
              {lost} label{lost > 1 ? 's' : ''} lost their geometry after the last rebuild. Select the new face or edge and label it again.</div>}
            {s.importNote && <div className="notice" style={{ marginTop: 6 }}>{s.importNote}
              <button className="link-btn" onClick={() => s.setImportNote('')}>Dismiss</button></div>}
            <div className="labels" style={{ marginTop: 6 }}>
              {s.intents.length === 0 && <span className="hint">No labels yet.</span>}
              {s.intents.map((it) => (
                <LabelRow key={it.id} it={it} tax={tax}
                  active={selection && it.target.type === selection.type && it.target.id === selection.id}
                  onClick={() => it.target.id != null && setSelection({ type: it.target.type, id: it.target.id })}
                  onRemove={() => s.removeIntent(it.id)} />
              ))}
            </div>
          </div>
        </>
      )}
      {tab === 'brief' && <Brief s={s} />}

      <div className="next-bar">
        <span className="hint">{s.intents.length ? 'The agent and the machinist see these labels. They aren\'t enforced yet: check the part after a fix.' : 'You can also skip labels and check right away.'}</span>
        <button className="btn primary" disabled={s.building} onClick={onContinue}>{s.building ? 'Building…' : 'Check part →'}</button>
      </div>
    </div>
  )
}
