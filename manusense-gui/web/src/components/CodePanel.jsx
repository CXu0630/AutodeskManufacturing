// Sample picker + CadQuery editor with line numbers.
import { useRef, useState } from 'react'
import { Sec } from './Chrome'

// onReplace: called when a paste replaces the whole text (or fills an empty editor), i.e. a different part.
export function CodeEditor({ value, onChange, onReplace, onSubmit, readOnly, height = 440 }) {
  const gutter = useRef(null)
  const lines = value.split('\n').length
  return (
    <div className={`code ${readOnly ? 'readonly' : ''}`} style={{ height }}>
      <div className="gutter" ref={gutter}>{Array.from({ length: lines }, (_, i) => i + 1).join('\n')}</div>
      <textarea value={value} spellCheck={false} readOnly={readOnly}
        onChange={(e) => onChange?.(e.target.value)}
        onPaste={(e) => {
          const t = e.target
          if (!value.trim() || (t.selectionStart === 0 && t.selectionEnd === value.length)) onReplace?.()
        }}
        onScroll={(e) => { if (gutter.current) gutter.current.scrollTop = e.target.scrollTop }}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) { e.preventDefault(); onSubmit?.(); return }   // check the part
          if (e.key === 'Escape') { e.target.blur(); return }   // leave the editor; Tab then moves on
          if (e.key === 'Tab' && !readOnly) {
            e.preventDefault()
            const t = e.target, s = t.selectionStart
            onChange?.(value.slice(0, s) + '    ' + value.slice(t.selectionEnd))
            requestAnimationFrame(() => { t.selectionStart = t.selectionEnd = s + 4 })
          }
        }} />
    </div>
  )
}

const ACCEPT = '.py,.json,.step,.stp,.iges,.igs,.stl,.obj,.ply,.off,.glb,.3mf'

export default function CodePanel({ s, onSubmit }) {
  const dirty = s.code !== s.builtCode
  const file = useRef(null)
  const [drag, setDrag] = useState(false)
  const conv = s.boot && s.convertReady
  const open = (f) => { if (f && !s.converting) s.openFile(f) }
  return (
    <div className={`panel ${drag ? 'drop' : ''}`}
      onDragOver={(e) => { e.preventDefault(); setDrag(true) }} onDragLeave={() => setDrag(false)}
      onDrop={(e) => { e.preventDefault(); setDrag(false); open(e.dataTransfer.files?.[0]) }}>
      <Sec no="01" title="Part" aside="CadQuery" />
      <div className="field">
        <span className="label">Open a file · or drop it here · or a check someone exported (.json)</span>
        <div className="row" style={{ alignItems: 'center' }}>
          <button className="btn" disabled={!!s.converting || s.building} onClick={() => file.current?.click()}>Open file…</button>
          <input ref={file} type="file" accept={ACCEPT} hidden onChange={(e) => { open(e.target.files?.[0]); e.target.value = '' }} />
          <span className="hint">CadQuery .py, or STEP / IGES / STL / OBJ{conv && !conv.ok ? ' (add a conversion key under API keys to convert CAD files)' : ', converted to CadQuery'}</span>
        </div>
        {s.converting && <div className="status-line busy">Converting {s.converting.name} to CadQuery: {s.converting.stage}… (about 30 s, up to 2 min if the service is idle)</div>}
        {s.fileNote && <div className="notice" style={{ marginTop: 8 }}>{s.fileNote}</div>}
      </div>
      <div className="field">
        <span className="label">Sample part</span>
        <select className="select" value={s.sampleKey} onChange={(e) => s.loadSample(e.target.value)}>
          {s.sampleKey.startsWith('custom') && <option value={s.sampleKey}>{s.sampleLabel} (yours)</option>}
          {s.boot?.samples.map((x) => <option key={x.key} value={x.key}>{x.label}</option>)}
        </select>
      </div>
      <div className="field">
        <span className="label">CadQuery code · paste your own or edit</span>
        <CodeEditor value={s.code} onChange={s.setCode} onReplace={s.markNewPart} onSubmit={onSubmit} />
      </div>
      {s.buildError && <div className="code-err">{s.buildError}
        {s.builtCode && <><br />The model shown is the last successful build; fix the code before checking.</>}</div>}
      <div className="row" style={{ marginTop: 12 }}>
        <button className="btn primary" disabled={s.building || !dirty} onClick={() => s.build(s.code)}>
          {s.building ? 'Building…' : dirty ? 'Build model' : 'Model is up to date'}
        </button>
        <button className="btn" disabled={!s.changed} onClick={s.resetToRevA}>Reset to rev A</button>
      </div>
      <p className="hint" style={{ margin: '10px 0 0' }}>The final shape must be assigned to a variable named <span className="mono">part</span> or <span className="mono">result</span>.
        Labels stay attached to the same geometry when you rebuild. <span className="mono">⌘/Ctrl+Enter</span> checks the part; Esc leaves the editor.</p>
    </div>
  )
}
