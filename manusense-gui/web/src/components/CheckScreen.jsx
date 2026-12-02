// Designer step 2: see what the shop will flag, apply fixes that respect the intent, compare with rev A.
import { useMemo, useState } from 'react'
import { Sec } from './Chrome'
import { CodeEditor } from './CodePanel'
import { LabelRow } from './IntentPanel'
import { labeledSets, PartHead } from './IntentScreen'
import PartViewer from './PartViewer'
import { CompareTable, DesignerIssue, FixedSince, issueAt, issueFaceColors, Metrics, QuoteBreakdown, RemovedFeatures, ReportNotice, Verdict } from './Issues'
import { usageLine, usageTitle } from '../lib/format'
import { lineDiff } from '../lib/diff'
import { exportReport } from '../lib/export'

export function BriefSummary({ brief }) {
  return (
    <>
      <p className="brief-line"><b>For:</b> {brief.purpose || <span className="hint">not stated</span>}</p>
      {brief.mates && <p className="brief-line"><b>Mates with:</b> {brief.mates}</p>}
      <p className="brief-line"><b>Material:</b> {brief.material}{brief.materialLocked ? ' (locked)' : ''} · <b>Qty</b> {brief.quantity}</p>
      {brief.envelope && <p className="brief-line"><b>Max size:</b> <span className="mono">{brief.envelope.map((v) => +(+v).toFixed(1)).join(' × ')} mm</span></p>}
      <p className="brief-line"><b>Priorities:</b> {brief.priorities.join(' › ')}</p>
    </>
  )
}

// What the designer agent changed and why, in one status line. Items it left alone are counted, not listed: they
// are internal ids ("F-04@internal_vertical_corner@23,23,4"), often a dozen of them.
const proposalText = (p) => !p ? '' : [
  ...(p.code_edit ? [p.code_edit.reason] : []), ...p.changes.map((c) => `${c.parameter} ${c.old} → ${c.new}: ${c.reason}`),
  ...p.tradeoffs.map((t) => `Trade-off: ${t}`),
  ...(p.unresolved.length ? [`Left ${p.unresolved.length} item${p.unresolved.length === 1 ? '' : 's'} as they were`] : []),
].join(' · ')

// The last agent change still in the code: what changed, and a way back.
// The last agent change still in the code: what changed, and a way back. A change made in this page session gets
// the full box; one restored from saved work (an earlier session) is a quiet line with its time, because a full
// "the agent changed your code" box on load read as a fix nobody had asked for.
export function AiChange({ s }) {
  const [show, setShow] = useState(false)
  const e = [...s.aiLog].reverse().find((x) => !x.undone)
  if (!e || e.before == null || e.after !== s.builtCode) return null
  const d = lineDiff(e.before, e.after)
  const diff = <div className="diff">{d.map((x, k) => <div key={k} className={x.t === '-' ? 'del' : x.t === '+' ? 'add' : ''}>{x.t === '…' ? '  …' : `${x.t} ${x.line}`}</div>)}</div>
  const undo = <button className="btn small" style={{ marginTop: 8 }} disabled={!!s.busy || s.building} onClick={() => s.undoAi(e.id)}>Undo this change</button>
  if (e.session !== s.session) {
    const when = e.at ? new Date(e.at).toLocaleString([], { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' }) : 'earlier'
    return (
      <div className="hint" style={{ marginTop: 12 }}>
        This code includes an earlier agent change: <b>{e.id}</b> ({e.card}), {when}.
        <button className="link-btn" onClick={() => setShow(!show)}>{show ? 'Hide the change' : 'Show the change'}</button>
        {show && <>{diff}{undo}</>}
      </div>
    )
  }
  return (
    <div className="notice" style={{ marginTop: 12 }}>
      <b>{e.id}: the agent changed your code</b> ({e.card}).
      Check the change before you rely on it: it can move or resize features you didn&apos;t ask about.
      {diff}{undo}
    </div>
  )
}

// The pipeline is always review, then fix: the fix buttons appear only once the validator agent has reviewed this
// version, and the designer agent works from that review (app/api.py).
// "20:31 EST": the review's time with its zone (round 3: a bare time next to UTC in the export).
const clock = (iso) => { try { return new Date(iso.replace(/([+-]\d\d)(\d\d)$/, '$1:$2')).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', timeZoneName: 'short' }) } catch { return iso.slice(11, 16) } }

const BUSY = {
  fix: 'The designer agent is working from the validator agent\'s review (a few minutes)…',
  fixall: 'The designer agent is working from the validator agent\'s review (a few minutes)…',
  review: 'The validator agent is reviewing the results (cross-checks and judgment calls; up to a few minutes)…',
}

export default function CheckScreen({ s, goIntent }) {
  const [sel, setSel] = useState(null)
  const [note, setNote] = useState('')
  const [msg, setMsg] = useState(null)       // {text, err}
  const [usage, setUsage] = useState(null)   // shown under the status line after a generation
  const rep = s.report
  const issues = rep?.issues || []
  const focus = issues.find((i) => i.id === sel) || null
  const labeled = useMemo(() => labeledSets(s.intents), [s.intents])
  const tax = s.boot?.taxonomy
  const open = rep?.summary?.issue_count
  const ai = s.aiReady
  const noAi = !!s.boot && !ai.ok
  const fixable = (i) => i.suggested_fix && !i.suggested_fix.blocked_by_intent

  const [fixing, setFixing] = useState(null)   // the card whose own fix is running
  const applyOne = async (target) => {
    setMsg(null); setUsage(null); setFixing(target.id)
    try { const r = await s.applyFix(target.id); setSel(null); setUsage(r.usage); setMsg({ text: `Applied to ${target.id}: ${proposalText(r.proposal)}` }) }
    catch (e) { setMsg({ text: `No change applied to ${target.id}: ${e.message}`, err: true }) }
    finally { setFixing(null) }
  }
  // Why a card's fix button is off, or null when it can run.
  const fixWhy = (iss) => (noAi ? 'Add your API key under "API keys" to use the agent.'
    : iss.suggested_fix?.blocked_by_intent ? 'Blocked by one of your locked labels.' : null)
  const applyAll = async () => {
    setMsg(null); setUsage(null)
    try {
      const r = await s.applyAll(); setSel(null); setUsage(r.usage)
      setMsg({ text: (r.proposal ? `Addressed ${r.applied.length} flag${r.applied.length === 1 ? '' : 's'}: ${proposalText(r.proposal)}`
        : 'Nothing left for the agent: every open flag is accepted by the shop, settled by the review, or needs a change by hand.') })
    } catch (e) { setMsg({ text: `No change applied: ${e.message}`, err: true }) }
  }
  const review = async () => {
    setMsg(null); setUsage(null)
    try { const r = await s.reviewNow(); setUsage(r.usage); setMsg({ text: 'Reviewed by the validator agent: judgment calls settled where the evidence allowed.' }) }
    catch (e) { setMsg({ text: e.message, err: true }) }
  }
  const send = () => {
    const iss = focus || issues[0]
    if (!iss) return
    s.postNote(iss.key, 'designer', note); setNote('')
  }

  return (
    <>
      <div className="grid3">
        <div>
          <div className="panel">
            <Sec no="01" title="Your intent" aside={<button className="btn small" onClick={goIntent}>Edit</button>} />
            <BriefSummary brief={s.brief} />
            <div className="labels mini-labels" style={{ marginTop: 12 }}>
              {s.intents.length === 0 && <span className="hint">No geometry labels. Every fix is allowed.</span>}
              {s.importNote && <div className="notice">{s.importNote}</div>}
              {s.intents.map((it) => <LabelRow key={it.id} it={it} tax={tax} compact />)}
            </div>
          </div>
          <div className="panel">
            <Sec no="" title="Current code" aside={s.changed ? 'edited since rev A' : 'rev A'} />
            <CodeEditor value={s.builtCode} readOnly height={260} />
            <p className="hint" style={{ margin: '8px 0 0' }}>Checked against <b>{s.shop?.name} · {s.shop?.machine}</b>, in {s.brief.material}{s.shopSaved ? ` · shop ${s.shopSource === 'machinist' || !s.shopSource ? 'set by the machinist' : s.shopSource}` : ''}.</p>
          </div>
        </div>

        <div className="panel">
          <Sec no="02" title="Model" aside="Click a colored face to see its issue" />
          <PartHead label={s.sampleLabel} mesh={s.mesh} from="Your part" />
          <PartViewer mesh={s.mesh} mode="view" faceColors={issueFaceColors(rep, sel)} labeled={labeled}
            onPick={(t) => { const iss = t && issueAt(rep, t.id); setSel(iss && iss.id !== sel ? iss.id : null) }}
            frameKey={s.sampleKey} loading={s.building || s.busy} height={470} />
          <div className="legend">
            <span><i style={{ background: '#D9480F' }} />High</span><span><i style={{ background: '#E8A317' }} />Medium</span>
            <span><i style={{ background: '#2F7D57' }} />Accepted by shop</span><span><i style={{ background: '#A8BFE3' }} />Your label</span>
          </div>
          <Metrics report={rep} base={s.changed ? s.baseReport : null} role="designer" usage={s.lastUsage} />
          <QuoteBreakdown report={rep} />
          <ReportNotice report={rep} />
          {rep && <p className="hint" style={{ margin: '10px 0 0' }}>Download this check:{' '}
            <button className="link-btn" onClick={() => exportReport(s, 'md')}>report (Markdown)</button>{' · '}
            <button className="link-btn" onClick={() => exportReport(s, 'json')}>data (JSON)</button></p>}
        </div>

        <div className="panel">
          <Sec no="03" title="What the shop will flag" aside={open != null ? `${open} open` : ''} />
          {!rep && <div className="empty">{s.analyzeError
            ? <><b>Check failed</b>{s.analyzeError}</> : <><b>Checking this model…</b>Results appear here when the check finishes.</>}</div>}
          {/* verdict is null when the validator could not run: no issues then means unchecked, not ready. */}
          {rep && issues.length + (rep.person_items?.length || 0) > 0 && (
            <div className={`source ${rep.reviewed ? 'reviewed' : ''}`}>
              {rep.reviewed
                ? <>Reviewed by the validator agent{rep.reviewed_at ? ` at ${clock(rep.reviewed_at)}` : ''}: judgment calls settled where it could.</>
                : <>Automatic checks only: not reviewed by the validator agent yet.{s.aiLog.some((e) => !e.undone && e.after === s.builtCode)
                  ? ' The agent changed the part, so this version needs its own review before the next fix.' : ''} Review below to unlock the designer agent&apos;s fixes.</>}
            </div>
          )}
          <Verdict report={rep} />
          {s.changed && <RemovedFeatures base={s.baseReport} now={rep} />}
          {rep && issues.length === 0 && (rep.verdict
            ? <div className="empty good"><b>Ready for the shop</b>No manufacturability issues against this shop profile.</div>
            : <div className="empty"><b>Not checked</b>The validator could not check this part; see the notice under the model.</div>)}
          <div className="issues">
            {issues.map((iss) => (
              <DesignerIssue key={iss.id} iss={iss} thread={s.thread[iss.key]} selected={sel === iss.id}
                onClick={() => setSel(sel === iss.id ? null : iss.id)}
                fix={rep.reviewed ? { run: () => applyOne(iss), disabled: !!s.busy || !fixable(iss) || noAi, working: fixing === iss.id, why: fixWhy(iss) } : null} />
            ))}
          </div>
          {issues.length > 0 && (
            <>
              <div className="actions">
                {rep?.reviewed ? (
                  <>
                    <button className="btn primary" disabled={noAi || !!s.busy || !issues.some(fixable)} onClick={applyAll}>Fix all with the designer agent</button>
                    <button className="btn" disabled={noAi || !!s.busy} onClick={review}
                      title="Run the validator agent again on this version and replace its review">Review again</button>
                  </>
                ) : (
                  <button className="btn primary" disabled={noAi || !!s.busy} onClick={review}
                    title="The validator agent reviews the results; then the designer agent can fix from its review">Review with the validator agent</button>
                )}
              </div>
              {!noAi && <div className="hint" style={{ marginTop: 6 }}>{rep?.reviewed ? 'Each fix takes 1–3 minutes and about $0.05–0.25 on your key.'
                : 'Step 1 of 2: the validator agent reviews the cards (2–4 minutes, about $0.10–0.20 on your key). Then you can ask the designer agent to fix them, one card or all.'}</div>}
            </>
          )}
          {/* Outside the card list's block: a fix that clears every card must not hide its own result. */}
          {noAi && issues.length > 0 && <div className="hint" style={{ marginTop: 8 }}>{ai.message}</div>}
          {s.busy && BUSY[s.busy] && <div className="status-line busy">{BUSY[s.busy]}</div>}
          {msg && <div className={`status-line ${msg.err ? 'err' : ''}`}>{msg.text}</div>}
          <AiChange s={s} />
          {usage && <div className="usage-line" title={usageTitle(usage)}>{usageLine(usage)}</div>}
          {issues.length > 0 && (
            <>
              <div className="field" style={{ marginTop: 12 }}>
                <span className="label">Note to the machinist · {focus ? focus.id : 'select an issue'}</span>
                <textarea className="textarea" rows={2} value={note} onChange={(e) => setNote(e.target.value)}
                  placeholder="e.g. This wall is thin on purpose, it's a flexure." />
              </div>
              <button className="btn small" disabled={!note.trim()} onClick={send}>Send note</button>
            </>
          )}
        </div>
      </div>

      <div className="panel" style={{ marginTop: 18 }}>
        <Sec no="04" title="Before / after" aside="Rev A as uploaded vs. your current version" />
        {s.changed && s.baseMesh && s.baseReport ? (
          <div className="compare">
            <div><div className="cap">Rev A</div><PartViewer mesh={s.baseMesh} faceColors={issueFaceColors(s.baseReport)} frameKey={'a' + s.sampleKey} height={280} showLabels={false} /></div>
            <div><div className="cap">Current</div><PartViewer mesh={s.mesh} faceColors={issueFaceColors(rep)} frameKey={'b' + s.sampleKey} height={280} showLabels={false} /></div>
            <div><div className="cap">Shop estimate</div><CompareTable base={s.baseReport} now={rep} />
              <FixedSince base={s.baseReport} now={rep} /></div>
          </div>
        ) : <div className="empty" style={{ textAlign: 'left' }}>Nothing to compare yet. Apply a fix, or edit the code in step 1 and rebuild,
            and rev A appears next to your current version with the change in price and issues.</div>}
      </div>
    </>
  )
}
