// All app state in one hook, shared by the Designer and Machinist screens.
// The backend is stateless: every call sends code, shop, intents and verdicts.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api } from './api'

const DEFAULT_BRIEF = {
  purpose: '', mates: '', quantity: 10, material: 'Aluminum 6061', materialLocked: false,
  envelope: null, priorities: ['Cost', 'Lead time', 'Strength', 'Weight', 'Appearance'],
}

// Merge /api/fix_costs results into a report; fixes without a result stop showing "estimating…".
const withImpacts = (rep, impacts) => rep && {
  ...rep,
  issues: rep.issues.map((i) => (i.suggested_fix?.cost_pending ? {
    ...i, suggested_fix: { ...i.suggested_fix, cost_pending: false, cost_impact_usd: impacts[i.id] ?? null },
  } : i)),
}

let nextCustom = 1   // pasted parts: custom-1, custom-2… (a new key reframes the viewers)
let nextId = 1
const newId = () => `I${String(nextId++).padStart(2, '0')}`

export function useManuSense() {
  const [boot, setBoot] = useState(null)              // {samples, taxonomy}
  const [shop, setShop] = useState(null)
  const [shopSaved, setShopSaved] = useState(false)
  const [sampleKey, setSampleKey] = useState('sensor_bracket')
  const [code, setCode] = useState('')                // editor text
  const [originalCode, setOriginalCode] = useState('')
  const [builtCode, setBuiltCode] = useState('')      // code behind the current mesh
  const [mesh, setMesh] = useState(null)
  const [baseMesh, setBaseMesh] = useState(null)
  const [building, setBuilding] = useState(false)
  const [buildError, setBuildError] = useState('')
  const [intents, setIntents] = useState([])
  const [brief, setBrief] = useState(DEFAULT_BRIEF)
  const [report, setReport] = useState(null)
  const [baseReport, setBaseReport] = useState(null)
  const [reportCode, setReportCode] = useState('')    // code the report was made for; shown only while it is builtCode
  const [analyzeError, setAnalyzeError] = useState('')
  const [verdicts, setVerdicts] = useState({})
  const [thread, setThread] = useState({})
  const [busy, setBusy] = useState('')
  const [lastUsage, setLastUsage] = useState(null)    // usage block of the last LLM generation
  const [aiTotal, setAiTotal] = useState({ runs: 0, usd: 0, unpriced: 0, tokIn: 0, tokOut: 0 })   // since the page loaded
  const intentsRef = useRef(intents)
  intentsRef.current = intents
  const newPartRef = useRef(false)                    // the editor's whole text was replaced by a paste

  // ---------------------------------------------------------------- build
  const build = useCallback(async (src) => {
    setBuilding(true); setBuildError('')
    try {
      const res = await api.build(src, intentsRef.current)
      if (res.status !== 'ok') { setBuildError(res.message); return false }
      setMesh(res.mesh); setBuiltCode(src)
      // A pasted part is a new rev A: not an edit of the sample. Its title, max size, baseline and labels start
      // fresh (the old labels point at another part's faces).
      if (newPartRef.current) {
        newPartRef.current = false
        setSampleKey(`custom-${nextCustom++}`); setOriginalCode(src); setBaseMesh(null)
        setIntents([]); intentsRef.current = []; setVerdicts({}); setThread({})
        setBrief((b) => ({ ...DEFAULT_BRIEF, quantity: b.quantity, envelope: [...res.mesh.bbox] }))
        return true
      }
      // Re-attach every label to the same geometry in the rebuilt part.
      setIntents((list) => list.map((it) => {
        const m = res.matches[it.id]
        if (!m) return it
        return { ...it, match: m.status, target: { ...it.target, id: m.id, fp: m.fp || it.target.fp, faces: m.faces || it.target.faces } }
      }))
      return true
    } catch (e) { setBuildError(e.message); return false } finally { setBuilding(false) }
  }, [])

  const loadSample = useCallback(async (key, samples) => {
    const s = (samples || boot?.samples || []).find((x) => x.key === key)
    if (!s) return
    newPartRef.current = false
    setSampleKey(key); setCode(s.code); setOriginalCode(s.code)
    setIntents([]); setVerdicts({}); setThread({}); setReport(null); setBaseReport(null); setBaseMesh(null)
    setBrief((b) => ({ ...DEFAULT_BRIEF, quantity: b.quantity, envelope: null }))
    intentsRef.current = []
    await build(s.code)
  }, [boot, build])

  useEffect(() => {
    (async () => {
      const [samples, taxonomy, defShop, shops] = await Promise.all([api.samples(), api.taxonomy(), api.defaultShop(), api.shops()])
      setBoot({ samples, taxonomy, shops }); setShop(defShop)
      await loadSample('sensor_bracket', samples)
    })().catch((e) => setBuildError(`Cannot reach the API: ${e.message}`))
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  // Envelope defaults to the part's bounding box the first time it builds.
  useEffect(() => {
    if (mesh && !brief.envelope) setBrief((b) => ({ ...b, envelope: [...mesh.bbox] }))
  }, [mesh]) // eslint-disable-line react-hooks/exhaustive-deps

  // ---------------------------------------------------------------- analyze
  const body = useMemo(() => ({
    code: builtCode, base_code: originalCode, shop, intents, verdicts, material: brief.material,
  }), [builtCode, originalCode, shop, intents, verdicts, brief.material])

  useEffect(() => {
    if (!builtCode || !shop) return
    let live = true
    const t = setTimeout(() => {
      setAnalyzeError('')
      api.analyze(body).then((r) => {
        if (!live) return
        setReport(r.report); setBaseReport(r.base_report || null); setReportCode(body.code)
        // Fix savings are slow (one rebuild + cost model run per fix): fill them in afterwards.
        if (!r.report.issues?.some((i) => i.suggested_fix?.cost_pending)) return
        api.fixCosts(body).then(({ impacts }) => {
          if (live) setReport((rep) => withImpacts(rep, impacts))
        }).catch(() => { if (live) setReport((rep) => withImpacts(rep, {})) })
      }).catch((e) => { if (live) { setReport(null); setBaseReport(null); setAnalyzeError(e.message) } })
    }, 150)
    return () => { live = false; clearTimeout(t) }
  }, [body]) // eslint-disable-line react-hooks/exhaustive-deps

  // Rev A geometry for before/after, built once the code has changed.
  useEffect(() => {
    if (builtCode && builtCode !== originalCode && !baseMesh) {
      api.build(originalCode, []).then((r) => r.status === 'ok' && setBaseMesh(r.mesh)).catch(() => {})
    }
  }, [builtCode, originalCode, baseMesh])

  // "Check part" checks the editor's code: build it first when it isn't the built model. False when the build
  // fails, so the caller stays on step 1 with the error instead of checking the previous model.
  const checkPart = useCallback(async () => {
    if (code !== builtCode) return build(code)
    setBuildError('')
    return !!builtCode
  }, [code, builtCode, build])

  // ---------------------------------------------------------------- LLM generations (minutes, paid)
  const sampleLabel = boot?.samples.find((s) => s.key === sampleKey)?.label || 'Custom part'

  // Keep each generation's token use and cost (r.usage, null when no API call was made).
  const metered = useCallback((r) => {
    if (r?.usage) {
      const u = r.usage
      setLastUsage(u)
      setAiTotal((t) => ({
        runs: t.runs + 1, usd: t.usd + (u.cost_usd ?? 0), unpriced: t.unpriced + (u.cost_usd == null ? 1 : 0),
        tokIn: t.tokIn + u.input_tokens, tokOut: t.tokOut + u.output_tokens,
      }))
    }
    return r
  }, [])

  const applyFix = useCallback(async (issueId) => {
    setBusy('fix')
    try {
      const r = metered(await api.fix({ ...body, brief, issue_id: issueId, part: sampleLabel }))
      setCode(r.code); await build(r.code)
      return r
    } finally { setBusy('') }
  }, [body, brief, build, metered, sampleLabel])

  const applyAll = useCallback(async () => {
    setBusy('fixall')
    try {
      const r = metered(await api.fixAll({ ...body, brief, part: sampleLabel }))
      if (r.proposal) { setCode(r.code); await build(r.code) }
      return r
    } finally { setBusy('') }
  }, [body, brief, build, metered, sampleLabel])

  // The validator's LLM review (OpenAI or Claude, set on the server), on demand: analyze alone stays instant.
  const reviewNow = useCallback(async () => {
    setBusy('review')
    try {
      const r = metered(await api.review({ ...body, part: sampleLabel }))
      setReport(r.report)
      return r
    } finally { setBusy('') }
  }, [body, metered, sampleLabel])

  const resetToRevA = useCallback(async () => {
    setCode(originalCode); await build(originalCode)
  }, [originalCode, build])

  // ---------------------------------------------------------------- intents
  const addIntent = useCallback((draft) => {
    const it = { ...draft, id: newId(), match: 'same' }
    setIntents((l) => [...l, it]); return it.id
  }, [])
  const updateIntent = useCallback((id, patch) => setIntents((l) => l.map((x) => (x.id === id ? { ...x, ...patch } : x))), [])
  const removeIntent = useCallback((id) => setIntents((l) => l.filter((x) => x.id !== id)), [])

  // ---------------------------------------------------------------- conversation
  const postNote = useCallback((check, role, text) => {
    if (!text?.trim()) return
    setThread((t) => ({ ...t, [check]: [...(t[check] || []), { role, text: text.trim() }] }))
  }, [])
  const setVerdict = useCallback((check, v) => setVerdicts((x) => ({ ...x, [check]: v })), [])

  const saveShop = useCallback((s) => { setShop(s); setShopSaved(true) }, [])

  // A report made for an earlier build is never shown: its face ids and verdict belong to another part.
  const current = !!builtCode && reportCode === builtCode

  return {
    boot, shop, shopSaved, saveShop, sampleKey, sampleLabel, loadSample,
    code, setCode, originalCode, builtCode, build, building, buildError, mesh, baseMesh, checkPart,
    markNewPart: () => { newPartRef.current = true },
    intents, addIntent, updateIntent, removeIntent, brief, setBrief,
    report: current ? report : null, baseReport: current ? baseReport : null, analyzeError,
    applyFix, applyAll, reviewNow, resetToRevA, busy, lastUsage, aiTotal,
    verdicts, setVerdict, thread, postNote,
    changed: builtCode && originalCode && builtCode !== originalCode,
  }
}
