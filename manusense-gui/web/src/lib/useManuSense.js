// All app state in one hook, shared by the Designer and Machinist screens.
// The backend is stateless: every call sends code, shop, intents and verdicts.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api } from './api'
import { loadKeys, saveKeys } from './keys'

const SAVE_KEY = 'manusense.v1'   // this browser's work: code, labels, brief, verdicts, notes, shop, AI log
const CAD = /\.(step|stp|iges|igs|stl|obj|ply|off|glb|3mf)$/i

function loadSaved() {
  try { return JSON.parse(localStorage.getItem(SAVE_KEY) || 'null') } catch { return null }
}

// A file's bytes as base64 (the API takes JSON).
const base64 = (file) => new Promise((resolve, reject) => {
  const r = new FileReader()
  r.onload = () => resolve(String(r.result).split(',')[1] || '')
  r.onerror = () => reject(r.error)
  r.readAsDataURL(file)
})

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

let nextCustom = 1
// This page load: agent changes logged now are "this session"; ones restored from saved work are earlier.
const SESSION = Math.random().toString(36).slice(2)   // pasted parts: custom-1, custom-2… (a new key reframes the viewers)
// Label ids: unique within the part's labels. The counter alone restarted at 1 after a reload, so new labels took ids
// of saved ones and re-attaching by id moved them onto each other's faces (usability round 3, R3-4).
let nextId = 1
const freshId = (list) => {
  const taken = new Set(list.map((x) => x.id))
  let id
  do { id = `I${String(nextId++).padStart(2, '0')}` } while (taken.has(id))
  return id
}
// Saved or imported labels with a repeated id get a new one.
const uniqueIds = (list) => {
  const seen = new Set()
  return (list || []).map((it) => {
    if (!it.id || seen.has(it.id)) it = { ...it, id: freshId([...seen].map((id) => ({ id })).concat(list)) }
    seen.add(it.id)
    return it
  })
}
// A pasted part's name: its first comment, up to a colon or full stop ("# Motor mount plate: holds…").
const firstComment = (src) => {
  const m = src.match(/^\s*#\s*([^\n]+)/m) || src.match(/^\s*"""\s*([^\n]+)/)
  return m ? m[1].split(/[:.]/)[0].trim().slice(0, 48) : ''
}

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
  const [aiLog, setAiLog] = useState([])              // every applied agent change: {id, kind, card, before, after, proposal, usage, at, undone}
  const [partName, setPartName] = useState('')        // an opened file's name, for custom parts
  const [converting, setConverting] = useState(null)  // {name, stage} while a CAD file converts
  const [fileNote, setFileNote] = useState('')        // how the last opened file was read (conversion deviation)
  const pendingName = useRef('')
  const [importNote, setImportNote] = useState('')    // labels an import left behind, said on both steps
  const [shopSource, setShopSource] = useState('')    // who last set the shop: 'machinist' or 'imported from <file>'
  const [keys, setKeysState] = useState(loadKeys)     // the user's API keys (lib/keys.js); never saved with the work
  const shopRef = useRef(shop)
  shopRef.current = shop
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
        setPartName(pendingName.current || firstComment(src)); pendingName.current = ''
        setIntents([]); intentsRef.current = []; setVerdicts({}); setThread({}); setAiLog([]); setImportNote('')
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

  // Load saved work: this browser's (localStorage) or a check file someone exported (the designer-machinist hand-off).
  const defShopRef = useRef(null)
  const restore = useCallback(async (w) => {
    newPartRef.current = false
    setShop({ ...defShopRef.current, ...w.shop }); setShopSaved(!!w.shopSaved)
    setSampleKey(w.sampleKey || `custom-${nextCustom++}`); setPartName(w.partName || ''); setCode(w.code); setOriginalCode(w.originalCode || w.code)
    const its = uniqueIds(w.intents)
    setIntents(its); intentsRef.current = its; setImportNote(w.importNote || ''); setShopSource(w.shopSource || '')
    setBrief({ ...DEFAULT_BRIEF, ...w.brief }); setVerdicts(w.verdicts || {}); setThread(w.thread || {})
    setAiLog(w.aiLog || []); setBaseMesh(null); setReport(null); setBaseReport(null)
    return build(w.code)
  }, [build])

  const loadSample = useCallback(async (key, samples) => {
    const s = (samples || boot?.samples || []).find((x) => x.key === key)
    if (!s) return
    newPartRef.current = false
    setSampleKey(key); setCode(s.code); setOriginalCode(s.code)
    setIntents([]); setVerdicts({}); setThread({}); setReport(null); setBaseReport(null); setBaseMesh(null)
    setAiLog([]); setFileNote(''); setPartName('')
    setBrief((b) => ({ ...DEFAULT_BRIEF, quantity: b.quantity, envelope: null }))
    intentsRef.current = []
    await build(s.code)
  }, [boot, build])

  useEffect(() => {
    (async () => {
      const [samples, taxonomy, defShop, shops, shopDefaults] = await Promise.all([
        api.samples(), api.taxonomy(), api.defaultShop(), api.shops(), api.shopDefaults()])
      setBoot({ samples, taxonomy, shops, shopDefaults })
      defShopRef.current = defShop
      const saved = loadSaved()
      if (!saved?.code) { setShop(defShop); return loadSample('sensor_bracket', samples) }
      await restore(saved)   // pick up where this browser left off (a reload used to lose everything)
    })().catch((e) => setBuildError(`Cannot reach the API: ${e.message}`))
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  // Save this browser's work whenever it changes (only once a part is built, so a failed boot saves nothing).
  useEffect(() => {
    if (!builtCode) return
    const t = setTimeout(() => {
      try {
        localStorage.setItem(SAVE_KEY, JSON.stringify({
          code, originalCode, sampleKey, partName, intents, brief, verdicts, thread, shop, shopSaved, aiLog,
          importNote, shopSource,
        }))
      } catch { /* storage full or blocked: work still lives in this tab */ }
    }, 400)
    return () => clearTimeout(t)
  }, [builtCode, code, originalCode, sampleKey, partName, intents, brief, verdicts, thread, shop, shopSaved, aiLog,
    importNote, shopSource])

  // Envelope defaults to the part's bounding box the first time it builds.
  useEffect(() => {
    if (mesh && !brief.envelope) setBrief((b) => ({ ...b, envelope: [...mesh.bbox] }))
  }, [mesh]) // eslint-disable-line react-hooks/exhaustive-deps

  // ---------------------------------------------------------------- analyze
  const body = useMemo(() => ({
    code: builtCode, base_code: originalCode, shop, intents, verdicts, material: brief.material,
    quantity: brief.quantity, envelope: brief.envelope,
  }), [builtCode, originalCode, shop, intents, verdicts, brief.material, brief.quantity, brief.envelope])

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
  const sampleLabel = boot?.samples.find((s) => s.key === sampleKey)?.label || partName || 'Custom part'

  // Keep each generation's token use and cost (r.usage, null when no API call was made).
  // Every applied agent change, so the designer can see and undo it and the machinist can see what the AI did.
  const log = useCallback((kind, card, before, r) => {
    // intents: the labels before the change, so Undo puts them back as they were (not "moved")
    setAiLog((l) => [...l, { id: `AI-${l.length + 1}`, kind, card, before, after: r.code, proposal: r.proposal,
      usage: r.usage, at: new Date().toISOString(), undone: false, intents: intentsRef.current, session: SESSION }])
  }, [])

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
      const card = report?.issues.find((i) => i.id === issueId)
      const r = metered(await api.fix({ ...body, brief, issue_id: issueId, part: sampleLabel }))
      log('fix', card ? `${card.id} · ${card.title}` : issueId, body.code, r)
      setCode(r.code); await build(r.code)
      return r
    } finally { setBusy('') }
  }, [body, brief, build, metered, sampleLabel, report, log])

  // Put the code back to before an agent change (the change stays in the log, marked undone).
  const undoAi = useCallback(async (id) => {
    const e = aiLog.find((x) => x.id === id)
    if (!e || e.undone || e.before == null) return
    setAiLog((l) => l.map((x) => (x.id === id ? { ...x, undone: true } : x)))
    if (e.intents) { setIntents(e.intents); intentsRef.current = e.intents }
    setCode(e.before); await build(e.before)
  }, [aiLog, build])

  const applyAll = useCallback(async () => {
    setBusy('fixall')
    try {
      const r = metered(await api.fixAll({ ...body, brief, part: sampleLabel }))
      if (r.proposal) { log('fixall', 'All open flags', body.code, r); setCode(r.code); await build(r.code) }
      return r
    } finally { setBusy('') }
  }, [body, brief, build, metered, sampleLabel, log])

  // The validator's LLM review (OpenAI or Claude, set on the server), on demand: analyze alone stays instant.
  const reviewNow = useCallback(async () => {
    setBusy('review')
    try {
      const r = metered(await api.review({ ...body, part: sampleLabel }))
      setReport(r.report)
      return r
    } finally { setBusy('') }
  }, [body, metered, sampleLabel])

  // Open a file: CadQuery .py goes straight into the editor; CAD and mesh files go through the conversion
  // service first (~30 s warm, ~2 min cold). Either way the file is a new part: its own rev A.
  const openFile = useCallback(async (file) => {
    setFileNote(''); setBuildError('')
    const stem = file.name.replace(/\.[^.]+$/, '')
    try {
      let src
      if (/\.json$/i.test(file.name)) {
        // A check exported with "data (JSON)": the whole state, so the other role can pick it up and answer.
        const d = JSON.parse(await file.text())
        if (d.schema === 'manusense-settings/1') throw new Error(`${file.name} is a settings file: drop it on the Design intent panel, or use Import settings there.`)
        if (!d.code || !d.report) throw new Error(`${file.name}: not a Manu-Sense check file (export one with "data (JSON)").`)
        setFileNote(`Opened the check ${file.name}, exported ${String(d.exported || '').slice(0, 16).replace('T', ' ')}.`)
        // The file's shop replaces the receiver's only if they say so (round 3: a machinist's own shop was overwritten).
        const takeShop = d.shop && JSON.stringify(d.shop) !== JSON.stringify(shopRef.current)
          && window.confirm(`Use the shop settings in ${file.name} (${d.shop.name})?\n\nOK: use the file's shop.\nCancel: keep yours.`)
        return await restore({ code: d.code, originalCode: d.rev_a_code, partName: d.part, intents: d.intents, brief: d.brief,
          verdicts: d.verdicts, thread: d.notes, shop: takeShop || !d.shop ? d.shop : shopRef.current, shopSaved: true,
          shopSource: takeShop ? `from ${file.name}` : 'machinist', aiLog: d.ai_changes || [] })   // without the code before each change: shown, not undoable
      }
      if (/\.py$/i.test(file.name)) {
        src = await file.text()
      } else if (CAD.test(file.name)) {
        setConverting({ name: file.name, stage: 'uploading' })
        const { job_id } = await api.convertStart(file.name, await base64(file))
        for (;;) {
          await new Promise((res) => setTimeout(res, 3000))
          const j = await api.convertPoll(job_id)
          if (j.status === 'failed') throw new Error(`Conversion failed${j.stage ? ` at ${j.stage}` : ''}: ${j.error || 'no reason given'}`)
          if (j.status === 'done') {
            src = j.code
            const rep = j.report || {}
            const h = rep.hausdorff_mm
            setFileNote(`Converted from ${file.name}: a CadQuery reconstruction, not your original model.`
              + (h != null ? ` Largest deviation ${(+h).toFixed(2)} mm${h > 1 ? ': features may be missing or wrong, small holes most often. Compare with your CAD before trusting the results.' : '.'}` : '')
              + (rep.warnings?.length ? ` ${rep.warnings.join(' ')}` : ''))
            break
          }
          setConverting({ name: file.name, stage: j.stage || j.status })
        }
      } else {
        throw new Error(`${file.name}: open a CadQuery .py file, a STEP, IGES, STL, OBJ, PLY, OFF, GLB or 3MF file, or an exported check (.json).`)
      }
      newPartRef.current = true; pendingName.current = stem
      setCode(src)
      return await build(src)
    } catch (e) { setBuildError(e.message); return false } finally { setConverting(null) }
  }, [build, restore])

  const resetToRevA = useCallback(async () => {
    setCode(originalCode); await build(originalCode)
  }, [originalCode, build])

  // ---------------------------------------------------------------- intents
  // A label on the same face and property as an existing one replaces it (no Locked + Prefer on one hole, no
  // duplicates); the newest says what the designer means now.
  const addIntent = useCallback((draft) => {
    setIntents((l) => {
      const same = (x) => x.target.type === draft.target.type && x.target.id === draft.target.id && x.property === draft.property
      const rest = l.filter((x) => !same(x))
      return [...rest, { ...draft, id: freshId(l), match: 'same' }]
    })
  }, [])
  const updateIntent = useCallback((id, patch) => setIntents((l) => l.map((x) => (x.id === id ? { ...x, ...patch } : x))), [])
  const removeIntent = useCallback((id) => setIntents((l) => l.filter((x) => x.id !== id)), [])

  // ---------------------------------------------------------------- conversation
  // Notes and verdicts belong to one card (its key: rule id + title), not to every card of the rule.
  const postNote = useCallback((key, role, text) => {
    if (!text?.trim()) return
    setThread((t) => ({ ...t, [key]: [...(t[key] || []), { role, text: text.trim() }] }))
  }, [])
  const setVerdict = useCallback((key, v) => setVerdicts((x) => ({ ...x, [key]: v })), [])

  const saveShop = useCallback((s, source = 'machinist') => { setShop(s); setShopSaved(true); setShopSource(source) }, [])

  // Paid services run only on the user's own keys (the server has none), billed to them.
  const aiReady = { ok: !!keys.llm, provider: keys.provider || 'openai',
    message: 'AI fixes and reviews need your API key: add it under "API keys" in the top bar. Until then, fix the part by hand using each card.' }
  const convertReady = { ok: !!keys.cadena }

  // A report made for an earlier build is never shown: its face ids and verdict belong to another part.
  const current = !!builtCode && reportCode === builtCode

  return {
    boot, shop, shopSaved, saveShop, sampleKey, sampleLabel, loadSample,
    code, setCode, originalCode, builtCode, build, building, buildError, mesh, baseMesh, checkPart,
    openFile, converting, fileNote, aiLog, undoAi, session: SESSION, keys, setKeys: (k) => setKeysState(saveKeys(k)), aiReady, convertReady,
    // A paste over the whole editor: a new part, or (if the designer says so) a new revision of this one, which keeps
    // its labels and rev A so Before/After shows the change. Cancel (and any test browser) means a new part.
    markNewPart: () => {
      const revision = !!builtCode && typeof window !== 'undefined'
        && window.confirm(`Is the pasted code a new revision of “${sampleLabel}”?\n\nOK: keep its labels and compare with its rev A.\nCancel: start a new part.`)
      newPartRef.current = !revision; setFileNote('')
    },
    importNote, setImportNote, shopSource,
    intents, addIntent, updateIntent, removeIntent, brief, setBrief,
    report: current ? report : null, baseReport: current ? baseReport : null, analyzeError,
    applyFix, applyAll, reviewNow, resetToRevA, busy, lastUsage, aiTotal,
    verdicts, setVerdict, thread, postNote,
    changed: builtCode && originalCode && builtCode !== originalCode,
  }
}
