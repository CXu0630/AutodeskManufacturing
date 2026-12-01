// A popup while something slow runs (agent fix or review, CAD conversion): what is happening, how long it takes, and
// that closing it doesn't stop the work. Closes itself when the work ends; a closed popup stays closed for that run.
import { useEffect, useRef, useState } from 'react'

const JOBS = {
  fix: ['The designer agent is fixing your part',
    'It works from the validator agent\'s review: tries changes and re-checks each one. This may take a few minutes.'],
  fixall: ['The designer agent is fixing your part',
    'It works through every open flag from the validator agent\'s review, trying changes and re-checking each one. This may take a few minutes.'],
  // a fix on a version not reviewed yet: the review runs first (app/api.py _propose)
  fix_review: ['The validator agent reviews your part, then the designer agent fixes it',
    'First the review settles the judgment calls, then the designer works from it, trying changes and re-checking each one. This may take several minutes.'],
  review: ['The validator agent is reviewing the results',
    'It cross-checks the measurements and settles the judgment calls it can. This may take a few minutes.'],
  convert: ['Converting your file to CadQuery',
    'About 30 seconds, or up to 2 minutes if the conversion service has been idle.'],
}

const mmss = (s) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`

export default function ProgressPopup({ s }) {
  const job = s.converting ? 'convert' : (s.busy === 'fix' || s.busy === 'fixall') && !s.report?.reviewed ? 'fix_review'
    : JOBS[s.busy] ? s.busy : null
  const [open, setOpen] = useState(false)
  const [secs, setSecs] = useState(0)
  const started = useRef(0)
  useEffect(() => {   // a new run: show it again and restart the clock
    if (!job) { setOpen(false); return }
    started.current = Date.now(); setSecs(0); setOpen(true)
    const t = setInterval(() => setSecs(Math.round((Date.now() - started.current) / 1000)), 1000)
    return () => clearInterval(t)
  }, [job])
  if (!job || !open) return null
  const [title, text] = JOBS[job]
  return (
    <div className="modal-back" onClick={() => setOpen(false)}>
      <div className="modal progress" role="dialog" aria-live="polite" aria-label={title} onClick={(e) => e.stopPropagation()}>
        <div className="spinner" aria-hidden />
        <h2>Hang tight: {title.charAt(0).toLowerCase() + title.slice(1)}…</h2>
        <p>{text}</p>
        {job === 'convert' && s.converting?.stage && <p className="hint">{s.converting.name}: {s.converting.stage}</p>}
        <p className="hint">Running for {mmss(secs)}. You can close this popup: the {job === 'convert' ? 'conversion' : 'agent'} keeps
          working, and the result appears on the page when it's done.</p>
        <button className="btn primary" onClick={() => setOpen(false)}>Close and keep working</button>
      </div>
    </div>
  )
}
