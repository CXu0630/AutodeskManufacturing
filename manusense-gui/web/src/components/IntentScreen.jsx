// Designer step 1: paste CadQuery, see the part, label faces / edges / points with design intent.
import { useEffect, useMemo, useState } from 'react'
import CodePanel from './CodePanel'
import IntentPanel from './IntentPanel'
import PartViewer from './PartViewer'
import { Sec } from './Chrome'

export function labeledSets(intents) {
  const out = { face: new Set(), edge: new Set(), point: new Set() }
  intents.forEach((it) => { if (it.target.id != null && out[it.target.type]) out[it.target.type].add(it.target.id) })
  return out
}

export function PartHead({ label, mesh, from }) {
  return (
    <div className="part-head">
      <div><div className="from">{from}</div><div className="name">{label}</div></div>
      <div className="dims">{mesh ? mesh.bbox.map((v) => +v.toFixed(2)).join(' × ') + ' mm' : ''}</div>
    </div>
  )
}

const MODES = [['face', 'Face'], ['edge', 'Edge'], ['point', 'Point']]

export default function IntentScreen({ s, goCheck }) {
  const [mode, setMode] = useState('face')
  const [selection, setSelection] = useState(null)
  const [also, setAlso] = useState([])          // more entities of the same type, added with shift-click
  const labeled = useMemo(() => labeledSets(s.intents), [s.intents])
  useEffect(() => { setSelection(null); setAlso([]) }, [s.sampleKey])   // another part: its face ids mean something else

  const pick = (t, additive) => {
    if (!t) { setSelection(null); setAlso([]); return }
    if (additive && selection && selection.type === t.type && selection.id !== t.id) {
      setAlso((l) => (l.some((x) => x.id === t.id) ? l.filter((x) => x.id !== t.id) : [...l, t]))
      return
    }
    setAlso([])
    setSelection((cur) => (cur && cur.type === t.type && cur.id === t.id ? null : t))
  }
  const changeMode = (m) => { setMode(m); setAlso([]); setSelection((cur) => (cur && cur.type === m ? cur : null)) }
  // "Select all like this": every hole of the same radius and axis (Priya's four motor holes), or every edge of the length.
  const similar = () => {
    if (!selection || !s.mesh) return
    const pool = selection.type === 'face' ? s.mesh.faces : selection.type === 'edge' ? s.mesh.edges : []
    const me = pool.find((x) => x.id === selection.id)?.fp
    if (!me) return
    const near = (a, b) => a != null && b != null && Math.abs(a - b) < 1e-3
    const same = pool.filter((x) => x.id !== selection.id && x.fp.kind === me.kind && (me.radius != null ? near(x.fp.radius, me.radius)
      && (!me.axis || x.fp.axis?.every((v, i) => near(Math.abs(v), Math.abs(me.axis[i])))) : near(x.fp.length ?? x.fp.area, me.length ?? me.area)))
    setAlso(same.map((x) => ({ type: selection.type, id: x.id })))
  }

  return (
    <div className="grid3">
      <CodePanel s={s} onSubmit={goCheck} />
      <div className="panel">
        <Sec no="02" title="Model" aside="Click to select · shift-click to add · drag to orbit · scroll to zoom" />
        <PartHead label={s.sampleLabel} mesh={s.mesh} from="Your part" />
        <PartViewer mesh={s.mesh} mode={mode} labeled={labeled} selected={selection} also={also} onPick={pick}
          frameKey={s.sampleKey + (s.mesh ? '' : '-')} loading={s.building} height={520}>
          <div className="tools">
            <div className="seg">
              {MODES.map(([m, l]) => <button key={m} className={mode === m ? 'on' : ''} onClick={() => changeMode(m)}>{l}</button>)}
            </div>
            {selection && selection.type !== 'point' && <button className="btn small" onClick={similar}>Select all like this</button>}
            {selection && <button className="btn small" onClick={() => { setSelection(null); setAlso([]) }}>Clear selection{also.length ? ` (${also.length + 1})` : ''}</button>}
          </div>
        </PartViewer>
        <div className="legend">
          <span><i style={{ background: '#2F5D9E' }} />Selected</span>
          <span><i style={{ background: '#A8BFE3' }} />Has a label</span>
          <span><i style={{ background: '#C9CBC6' }} />No label</span>
          <span style={{ marginLeft: 'auto', color: 'var(--ink3)' }}>
            {s.mesh ? `${s.mesh.faces.length} faces · ${s.mesh.edges.length} edges · ${s.mesh.vertices.length} points` : ''}
          </span>
        </div>
      </div>
      <IntentPanel s={s} selection={selection} also={also} setSelection={(t) => { setMode(t.type); setAlso([]); setSelection(t) }} onContinue={goCheck} />
    </div>
  )
}
