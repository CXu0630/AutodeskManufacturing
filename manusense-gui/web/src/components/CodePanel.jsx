// Sample picker + CadQuery editor with line numbers.
import { useRef } from 'react'
import { Sec } from './Chrome'

// onReplace: called when a paste replaces the whole text (or fills an empty editor), i.e. a different part.
export function CodeEditor({ value, onChange, onReplace, readOnly, height = 440 }) {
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

export default function CodePanel({ s }) {
  const dirty = s.code !== s.builtCode
  return (
    <div className="panel">
      <Sec no="01" title="Part" aside="CadQuery" />
      <div className="field">
        <span className="label">Sample part</span>
        <select className="select" value={s.sampleKey} onChange={(e) => s.loadSample(e.target.value)}>
          {s.sampleKey.startsWith('custom') && <option value={s.sampleKey}>{s.sampleLabel} (pasted)</option>}
          {s.boot?.samples.map((x) => <option key={x.key} value={x.key}>{x.label}</option>)}
        </select>
      </div>
      <div className="field">
        <span className="label">CadQuery code · paste your own or edit</span>
        <CodeEditor value={s.code} onChange={s.setCode} onReplace={s.markNewPart} />
      </div>
      {s.buildError && <div className="code-err">{s.buildError}
        {s.builtCode && <><br />The model shown is the last successful build; fix the code before checking.</>}</div>}
      <div className="row" style={{ marginTop: 12 }}>
        <button className="btn primary" disabled={s.building || !dirty} onClick={() => s.build(s.code)}>
          {s.building ? 'Building…' : dirty ? 'Build model' : 'Model is up to date'}
        </button>
        <button className="btn" disabled={!s.changed} onClick={s.resetToRevA}>Reset to rev A</button>
      </div>
      <p className="hint" style={{ margin: '10px 0 0' }}>The final shape must be assigned to a variable named <span className="mono">part</span>.
        Labels stay attached to the same geometry when you rebuild.</p>
    </div>
  )
}
