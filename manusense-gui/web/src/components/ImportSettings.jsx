// Import settings from an earlier part: its brief, its shop settings, and its design-intent labels re-attached to
// this part's geometry by fingerprint (topology.match_targets, as after a rebuild). Each label shows how it matched;
// lost labels can't come in. Accepts a settings file ("Export settings") or a whole check ("data (JSON)").
import { useEffect, useState } from 'react'
import { api } from '../lib/api'
import { describeTarget, targetName } from '../lib/format'
import { propLabel, strictLabel } from './IntentPanel'

const BRIEF_KEYS = ['purpose', 'mates', 'quantity', 'material', 'materialLocked', 'envelope', 'priorities']
const MATCH = { same: 'exact match', reshaped: 'same place, resized', moved: 'moved', lost: 'no match on this part' }

const dist = (a, b) => (a && b ? Math.hypot(...a.map((v, i) => v - b[i])) : null)

// file: a settings file dropped on the Design intent panel, read at once.
export default function ImportSettings({ s, file, onClose }) {
  const tax = s.boot?.taxonomy
  const [src, setSrc] = useState(null)     // {name, part, brief, shop, labels: [{it, m, on}]}
  const [use, setUse] = useState({ brief: true, labels: true, shop: true })
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const [drag, setDrag] = useState(false)

  const read = async (file) => {
    setErr(''); setBusy(true)
    try {
      const d = JSON.parse(await file.text())
      const intents = (d.intents || []).map((it, k) => ({ ...it, id: `imp-${k}` }))
      if (!d.brief && !intents.length && !d.shop) throw new Error('No settings in this file (export them with "Export settings" or "data (JSON)").')
      // Match the labels against this part's current geometry.
      const res = intents.length ? await api.build(s.builtCode, intents) : { matches: {} }
      if (res.status && res.status !== 'ok') throw new Error(`This part doesn't build: ${res.message}`)
      const labels = intents.map((it) => {
        const m = res.matches?.[it.id] || { status: 'lost' }
        return { it, m, on: m.status === 'same' || m.status === 'reshaped' }
      })
      setSrc({ name: file.name, part: d.part, brief: d.brief, shop: d.shop, labels })
      setUse({ brief: !!d.brief, labels: labels.some((l) => l.on), shop: !!d.shop })
    } catch (e) { setErr(e.message) } finally { setBusy(false) }
  }

  useEffect(() => { if (file) read(file) }, [file]) // eslint-disable-line react-hooks/exhaustive-deps

  const apply = () => {
    if (use.brief && src.brief) {
      const b = Object.fromEntries(BRIEF_KEYS.filter((k) => k in src.brief).map((k) => [k, src.brief[k]]))
      s.setBrief({ ...s.brief, ...b })
    }
    if (use.shop && src.shop) s.saveShop({ ...s.shop, ...src.shop }, `imported from ${src.name}`)
    // Say which labels stayed behind, on both steps, so a dropped Locked label isn't silent (round 3, R3-7).
    const left = use.labels ? src.labels.filter((l) => !l.on || l.m.status === 'lost') : src.labels
    s.setImportNote(left.length ? `${left.length} label${left.length === 1 ? '' : 's'} from ${src.name} not carried over: `
      + left.map(({ it, m }) => `${propLabel(tax, it)} (${strictLabel(tax, it.strictness)}) on ${targetName(it.target)}, ${MATCH[m.status]}`).join('; ') : '')
    if (use.labels) {
      const have = new Set(s.intents.map((x) => `${x.target.type}:${x.target.id}:${x.property}`))
      for (const { it, m, on } of src.labels) {
        if (!on || m.status === 'lost') continue
        const target = { ...it.target, id: m.id, fp: m.fp || it.target.fp, faces: m.faces || it.target.faces }
        if (have.has(`${target.type}:${target.id}:${it.property}`)) continue   // already labelled the same way
        const { id, match, ...rest } = it   // eslint-disable-line no-unused-vars
        s.addIntent({ ...rest, target })
      }
    }
    onClose()
  }

  const toggle = (k) => setSrc((x) => ({ ...x, labels: x.labels.map((l, i) => (i === k ? { ...l, on: !l.on } : l)) }))
  const n = src?.labels.filter((l) => l.on && l.m.status !== 'lost').length ?? 0

  return (
    <div className="modal-back" onClick={onClose}>
      <div className="modal" role="dialog" aria-label="Import settings" onClick={(e) => e.stopPropagation()}>
        <h2>Import settings</h2>
        <p className="hint">From an earlier part or revision: its part brief, shop settings and design-intent labels. Labels are
          matched to this part&apos;s geometry by shape, size and position, like after a rebuild; only ones that match can come in.</p>
        {!src && !busy && (
          <label className={`drop-zone ${drag ? 'on' : ''}`}
            onDragOver={(e) => { e.preventDefault(); setDrag(true) }} onDragLeave={() => setDrag(false)}
            onDrop={(e) => { e.preventDefault(); setDrag(false); const f = e.dataTransfer.files?.[0]; if (f) read(f) }}>
            <b>Drop a settings file here</b> or click to choose one
            <span className="hint">From “Export settings”, or a whole check from “data (JSON)”</span>
            <input type="file" accept=".json" hidden onChange={(e) => e.target.files?.[0] && read(e.target.files[0])} />
          </label>
        )}
        {busy && <div className="status-line busy">Matching labels to this part…</div>}
        {err && <div className="status-line err">{err}</div>}
        {src && (
          <>
            <p className="hint">From <b>{src.name}</b>{src.part ? ` (${src.part})` : ''} onto <b>{s.sampleLabel}</b>.</p>
            {src.brief && <label className="check"><input type="checkbox" checked={use.brief} onChange={() => setUse({ ...use, brief: !use.brief })} />
              Part brief: {src.brief.material}, qty {src.brief.quantity}{src.brief.purpose ? `, “${src.brief.purpose.slice(0, 50)}”` : ''}</label>}
            {src.shop && <label className="check"><input type="checkbox" checked={use.shop} onChange={() => setUse({ ...use, shop: !use.shop })} />
              Shop settings: {src.shop.name} · {src.shop.machine}{src.shop.profile ? ` (shops/${src.shop.profile}.yaml)` : ''}</label>}
            {src.labels.length > 0 && <>
              <label className="check"><input type="checkbox" checked={use.labels} onChange={() => setUse({ ...use, labels: !use.labels })} />
                Labels: {n} of {src.labels.length} selected</label>
              <div className="import-labels">
                {src.labels.map(({ it, m, on }, k) => {
                  const d = m.status === 'moved' ? dist(it.target.fp?.center, m.fp?.center) : null
                  return (
                    <label key={k} className={`check ${m.status === 'lost' ? 'lost' : ''}`}>
                      <input type="checkbox" checked={on && m.status !== 'lost'} disabled={!use.labels || m.status === 'lost'} onChange={() => toggle(k)} />
                      <span><b>{propLabel(tax, it)}</b> · {strictLabel(tax, it.strictness)} · {targetName(it.target)}, {describeTarget(it.target)}
                        <br /><span className={`match ${m.status}`}>{MATCH[m.status]}{d != null ? ` ${d.toFixed(1)} mm` : ''}{m.id != null ? ` → ${it.target.type} ${m.id}` : ''}</span></span>
                    </label>
                  )
                })}
              </div>
              <span className="hint">Moved matches are off by default: check them on the model before importing a Locked label onto a moved face.</span>
            </>}
          </>
        )}
        <div className="row" style={{ marginTop: 16 }}>
          {src && <button className="btn primary" onClick={apply}>Import</button>}
          <button className="btn" onClick={onClose}>Cancel</button>
        </div>
      </div>
    </div>
  )
}
