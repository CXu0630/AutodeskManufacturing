// "API keys": the user's own keys for the paid services (AI fixes and reviews, CAD conversion). See lib/keys.js.
import { useState } from 'react'

const PROVIDERS = [['openai', 'OpenAI', 'sk-…', 'platform.openai.com → API keys'],
  ['claude', 'Anthropic (Claude)', 'sk-ant-…', 'console.anthropic.com → API keys']]

export default function KeysDialog({ s, onClose }) {
  const st = s.boot?.status
  const [k, setK] = useState({ ...s.keys, provider: s.keys.provider || st?.ai?.provider || 'openai' })
  const [show, setShow] = useState(false)
  const set = (patch) => setK((x) => ({ ...x, ...patch }))
  const prov = PROVIDERS.find((p) => p[0] === k.provider) || PROVIDERS[0]
  const server = st?.ai_by_provider?.[k.provider]?.ok
  const save = () => { s.setKeys(k); onClose() }
  const clear = () => { s.setKeys({ provider: '', llm: '', cadena: '', remember: false }); onClose() }
  return (
    <div className="modal-back" onClick={onClose}>
      <div className="modal" role="dialog" aria-label="API keys" onClick={(e) => e.stopPropagation()}>
        <h2>API keys</h2>
        <p className="hint">Only the paid features need them: the AI fix and review buttons, and opening CAD or mesh files.
          Keys stay in this browser and go only to this Manu-Sense server, which uses them for your request and keeps nothing.
          Each AI run is billed to your key (the top bar shows its cost).</p>

        <div className="field"><span className="label">AI provider</span>
          <div className="seg full">{PROVIDERS.map(([id, label]) => (
            <button key={id} className={k.provider === id ? 'on' : ''} onClick={() => set({ provider: id })}>{label}</button>))}</div>
        </div>
        <div className="field"><span className="label">{prov[1]} API key</span>
          <input className="input mono" type={show ? 'text' : 'password'} autoComplete="off" spellCheck={false}
            placeholder={server && !k.llm ? 'not needed: the server has one' : prov[2]} value={k.llm} onChange={(e) => set({ llm: e.target.value })} />
          <span className="hint">From {prov[3]}.</span>
        </div>
        <div className="field"><span className="label">Conversion key (CAD and mesh files)</span>
          <input className="input mono" type={show ? 'text' : 'password'} autoComplete="off" spellCheck={false}
            placeholder={st?.convert?.ok && !k.cadena ? 'not needed: the server has one' : 'cdn_…'} value={k.cadena} onChange={(e) => set({ cadena: e.target.value })} />
          <span className="hint">Issued by the project owner. CadQuery .py files open without it.</span>
        </div>
        <label className="check"><input type="checkbox" checked={show} onChange={(e) => setShow(e.target.checked)} />Show keys</label>
        <label className="check"><input type="checkbox" checked={k.remember} onChange={(e) => set({ remember: e.target.checked })} />
          Remember on this computer (otherwise until this tab closes). Don&apos;t tick this on a shared computer.</label>

        <div className="row" style={{ marginTop: 16 }}>
          <button className="btn primary" onClick={save}>Save</button>
          <button className="btn" onClick={onClose}>Cancel</button>
          <button className="btn ghost" style={{ marginLeft: 'auto' }} onClick={clear}>Remove my keys</button>
        </div>
      </div>
    </div>
  )
}
