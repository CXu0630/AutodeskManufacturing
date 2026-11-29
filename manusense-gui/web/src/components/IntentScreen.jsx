// Designer step 1: paste CadQuery, see the part, label faces / edges / points with design intent.
import { useMemo, useState } from 'react'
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
  const labeled = useMemo(() => labeledSets(s.intents), [s.intents])

  const pick = (t) => {
    if (!t) return setSelection(null)
    setSelection((cur) => (cur && cur.type === t.type && cur.id === t.id ? null : t))
  }
  const changeMode = (m) => { setMode(m); setSelection((cur) => (cur && cur.type === m ? cur : null)) }

  return (
    <div className="grid3">
      <CodePanel s={s} />
      <div className="panel">
        <Sec no="02" title="Model" aside="Click to select · drag to orbit · scroll to zoom" />
        <PartHead label={s.sampleLabel} mesh={s.mesh} from="Your part" />
        <PartViewer mesh={s.mesh} mode={mode} labeled={labeled} selected={selection} onPick={pick}
          frameKey={s.sampleKey + (s.mesh ? '' : '-')} loading={s.building} height={520}>
          <div className="tools">
            <div className="seg">
              {MODES.map(([m, l]) => <button key={m} className={mode === m ? 'on' : ''} onClick={() => changeMode(m)}>{l}</button>)}
            </div>
            {selection && <button className="btn small" onClick={() => setSelection(null)}>Clear selection</button>}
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
      <IntentPanel s={s} selection={selection} setSelection={(t) => { setMode(t.type); setSelection(t) }} onContinue={goCheck} />
    </div>
  )
}
