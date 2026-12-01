// Designer step 2: see what the shop will flag, apply fixes that respect the intent, compare with rev A.
import { useMemo, useState } from 'react'
import { Sec } from './Chrome'
import { CodeEditor } from './CodePanel'
import { LabelRow } from './IntentPanel'
import { labeledSets, PartHead } from './IntentScreen'
import PartViewer from './PartViewer'
import { CompareTable, DesignerIssue, issueAt, issueFaceColors, Metrics, ReportNotice } from './Issues'
import { usageLine, usageTitle } from '../lib/format'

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

// What the designer agent changed and why, in one status line.
const proposalText = (p) => !p ? '' : [
  ...(p.code_edit ? [p.code_edit.reason] : []), ...p.changes.map((c) => `${c.parameter} ${c.old} → ${c.new}: ${c.reason}`),
  ...p.tradeoffs.map((t) => `Trade-off: ${t}`), ...p.unresolved.map((u) => `Left alone: ${u}`),
].join(' · ')

const BUSY = {
  fix: 'The designer agent is working on a change (it inspects the part and re-checks candidates; a few minutes)…',
  fixall: 'The designer agent is working on a change (it inspects the part and re-checks candidates; a few minutes)…',
  review: 'The validator agent is reviewing the results (cross-checks and judgment calls; up to a few minutes)…',
}

export default function CheckScreen({ s, goIntent }) {
  const [sel, setSel] = useState(null)
  const [note, setNote] = useState('')
  const [msg, setMsg] = useState('')
  const [usage, setUsage] = useState(null)   // shown under the status line after a generation
  const rep = s.report
  const issues = rep?.issues || []
  const focus = issues.find((i) => i.id === sel) || null
  const labeled = useMemo(() => labeledSets(s.intents), [s.intents])
  const tax = s.boot?.taxonomy
  const open = rep?.summary?.issue_count

  const applyOne = async () => {
    const target = focus || issues.find((i) => i.suggested_fix && !i.suggested_fix.blocked_by_intent)
    if (!target) return
    setMsg(''); setUsage(null)
    try { const r = await s.applyFix(target.id); setSel(null); setUsage(r.usage); setMsg(`Applied to ${target.id}: ${proposalText(r.proposal)}`) }
    catch (e) { setMsg(`No change applied: ${e.message}`) }
  }
  const applyAll = async () => {
    setMsg(''); setUsage(null)
    try {
      const r = await s.applyAll(); setSel(null); setUsage(r.usage)
      setMsg(r.proposal ? `Addressed ${r.applied.length} flag${r.applied.length === 1 ? '' : 's'}: ${proposalText(r.proposal)}`
        : 'Nothing left to fix: every open flag is accepted by the shop.')
    } catch (e) { setMsg(`No change applied: ${e.message}`) }
  }
  const review = async () => {
    setMsg(''); setUsage(null)
    try { const r = await s.reviewNow(); setUsage(r.usage); setMsg('Reviewed by the validator agent: judgment calls settled where the evidence allowed.') }
    catch (e) { setMsg(e.message) }
  }
  const send = () => {
    const iss = focus || issues[0]
    if (!iss) return
    s.postNote(iss.check, 'designer', note); setNote('')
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
              {s.intents.map((it) => <LabelRow key={it.id} it={it} tax={tax} compact />)}
            </div>
          </div>
          <div className="panel">
            <Sec no="" title="Current code" aside={s.changed ? 'edited since rev A' : 'rev A'} />
            <CodeEditor value={s.builtCode} readOnly height={260} />
            <p className="hint" style={{ margin: '8px 0 0' }}>Checked against <b>{s.shop?.name} · {s.shop?.machine}</b>, {s.shop?.material}{s.shopSaved ? ' · profile updated by the machinist' : ''}.</p>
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
          <ReportNotice report={rep} />
        </div>

        <div className="panel">
          <Sec no="03" title="What the shop will flag" aside={open != null ? `${open} open` : ''} />
          {!rep && <div className="empty">{s.analyzeError
            ? <><b>Check failed</b>{s.analyzeError}</> : <><b>Checking this model…</b>Results appear here when the check finishes.</>}</div>}
          {/* verdict is null when the validator could not run: no issues then means unchecked, not ready. */}
          {rep && issues.length === 0 && (rep.verdict
            ? <div className="empty good"><b>Ready for the shop</b>No manufacturability issues against this shop profile.</div>
            : <div className="empty"><b>Not checked</b>The validator could not check this part; see the notice under the model.</div>)}
          <div className="issues">
            {issues.map((iss) => (
              <DesignerIssue key={iss.id} iss={iss} thread={s.thread[iss.check]} selected={sel === iss.id}
                onClick={() => setSel(sel === iss.id ? null : iss.id)} />
            ))}
          </div>
          {issues.length > 0 && (
            <>
              <div className="actions">
                <button className="btn primary" disabled={!!s.busy || (focus ? (!focus.suggested_fix || focus.suggested_fix.blocked_by_intent)
                  : !issues.some((i) => i.suggested_fix && !i.suggested_fix.blocked_by_intent))} onClick={applyOne}>
                  {focus ? `Ask the agent to fix · ${focus.id}` : 'Ask the agent to fix the first flag'}
                </button>
                <button className="btn" disabled={!!s.busy} onClick={applyAll}>Fix all with the designer agent</button>
                <button className="btn" disabled={!!s.busy || rep?.reviewed} onClick={review}>
                  {rep?.reviewed ? 'Reviewed by the validator agent' : 'Review with the validator agent'}
                </button>
              </div>
            </>
          )}
          {/* Outside the card list's block: a fix that clears every card must not hide its own result. */}
          {s.busy && BUSY[s.busy] && <div className="status-line">{BUSY[s.busy]}</div>}
          {msg && <div className="status-line">{msg}</div>}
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
            <div><div className="cap">Shop estimate</div><CompareTable base={s.baseReport} now={rep} /></div>
          </div>
        ) : <div className="empty" style={{ textAlign: 'left' }}>Nothing to compare yet. Apply a fix, or edit the code in step 1 and rebuild,
            and rev A appears next to your current version with the change in cost and lead time.</div>}
      </div>
    </>
  )
}
