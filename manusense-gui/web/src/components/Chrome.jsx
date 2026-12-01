// Brand mark, start screen, top bar, section header.
import { kTok, money } from '../lib/format'

export function Mark({ size = 22 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="#18191B" strokeWidth="1.2" aria-hidden>
      <circle cx="12" cy="12" r="8.5" /><path d="M12 1.5v21M1.5 12h21" />
      <path d="M12 3.5a8.5 8.5 0 0 1 8.5 8.5H12z" fill="#18191B" /><path d="M12 20.5A8.5 8.5 0 0 1 3.5 12H12z" fill="#18191B" />
    </svg>
  )
}

export function Sec({ no, title, aside }) {
  return <div className="sec"><span className="no">{no}</span><span className="t">{title}</span>{aside && <span className="aside">{aside}</span>}</div>
}

function RoleCard({ no, who, title, text, items, cta, primary, onClick }) {
  return (
    <div className="rc">
      <div className="no"><span>{no}</span><span>{who}</span></div>
      <h2>{title}</h2><p>{text}</p>
      <ul>{items.map((x, i) => <li key={x}><span>{String(i + 1).padStart(2, '0')}</span>{x}</li>)}</ul>
      <button className={`btn ${primary ? 'primary' : ''}`} onClick={onClick}>{cta}<span>→</span></button>
    </div>
  )
}

export function RoleScreen({ onPick }) {
  return (
    <div className="start">
      <div className="kicker"><Mark size={16} /><span>Manu-Sense · CNC manufacturability · 24-679 × Autodesk</span></div>
      <h1>Design intent, meet shop reality.<br /><em>On the same faces.</em></h1>
      <p className="lede">Manu-Sense checks a CadQuery part against one shop's real tools and limits, then keeps the designer
        and the machinist talking about the exact faces that matter. Who are you today?</p>
      <div className="cards">
        <RoleCard no="01" who="Designer" title="I design the part" primary onClick={() => onPick('designer')}
          text="Bring a CadQuery model, mark what must not change, and see the smallest change that makes it manufacturable."
          items={['Label faces and edges with your intent', 'See what this shop can\'t cut, and why', 'Apply a fix that respects your intent']}
          cta="Enter as designer" />
        <RoleCard no="02" who="Machinist" title="I make the part" onClick={() => onPick('machinist')}
          text="Teach the tool your machines and cutters once. Review flagged parts, read the designer's intent, and reply."
          items={['Set tools, reach and minimum walls', 'See what the designer locked and why', 'Confirm or override each flag']}
          cta="Enter as machinist" />
      </div>
      <div className="start-foot"><span>Switch roles any time from the top bar.</span><span>Prototype · checks: CNC milling ruleset v2.0 · prices: placeholder shop rates</span></div>
    </div>
  )
}

// stale: the editor has code that isn't built, so the issue count belongs to the previous model: grey, not green/red.
export function TopBar({ role, setRole, step, setStep, intentCount, openIssues, stale, aiTotal, onKeys, keysSet, onGlossary }) {
  return (
    <div className="topbar">
      <div className="brand"><Mark /><span className="word">MANU&#8209;SENSE</span><span className="ctx">CNC manufacturability check</span></div>
      {role === 'designer' && (
        <div className="stepper">
          <button className={step === 'intent' ? 'on' : ''} onClick={() => setStep('intent')}>
            <span className="n">1</span>Part &amp; intent{intentCount ? <span className="chip intent">{intentCount}</span> : null}
          </button>
          <span className="sep" />
          <button className={step === 'check' ? 'on' : ''} onClick={() => setStep('check')}>
            <span className="n">2</span>Check &amp; fix{openIssues != null ? <span className={`chip ${stale ? 'ghost' : openIssues ? 'high' : 'ok'}`}
              title={stale ? 'For the last built model. Your code has changes that aren\'t checked yet.' : undefined}>{openIssues}</span> : null}
          </button>
        </div>
      )}
      <button className="btn small ghost keys-btn" onClick={onGlossary} title="Plain words for the shop terms">Glossary</button>
      <button className="btn small ghost" onClick={onKeys} title="Your API keys for AI fixes and CAD conversion">
        API keys{keysSet ? <span className="chip ok">set</span> : null}</button>
      <div className="seg">
        <button className={role === 'designer' ? 'on' : ''} onClick={() => setRole('designer')}>Designer</button>
        <button className={role === 'machinist' ? 'on' : ''} onClick={() => setRole('machinist')}>Machinist</button>
      </div>
      {aiTotal?.runs > 0 && (
        <span className="ai-total" title={`LLM generations since this page loaded\n${aiTotal.tokIn.toLocaleString('en-US')} tokens in · ${aiTotal.tokOut.toLocaleString('en-US')} out${aiTotal.unpriced ? `\n${aiTotal.unpriced} run(s) on a model with no price: not in the $ total` : ''}`}>
          AI {money(aiTotal.usd)} · {aiTotal.runs} run{aiTotal.runs === 1 ? '' : 's'} · {kTok(aiTotal.tokIn + aiTotal.tokOut)} tok{aiTotal.unpriced ? ` · ${aiTotal.unpriced} unpriced` : ''}
        </span>
      )}
    </div>
  )
}
