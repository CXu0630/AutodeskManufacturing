import { useState } from 'react'
import { RoleScreen, TopBar } from './components/Chrome'
import IntentScreen from './components/IntentScreen'
import CheckScreen from './components/CheckScreen'
import MachinistScreen from './components/MachinistScreen'
import KeysDialog from './components/KeysDialog'
import Glossary from './components/Glossary'
import ProgressPopup from './components/ProgressPopup'
import { useManuSense } from './lib/useManuSense'

export default function App() {
  const s = useManuSense()
  const [role, setRole] = useState(null)          // null = start screen
  const [step, setStep] = useState('intent')      // designer: 'intent' | 'check'
  const [keysOpen, setKeysOpen] = useState(false)
  const [glossOpen, setGlossOpen] = useState(false)

  if (!role) return <RoleScreen onPick={setRole} />

  // Step 2 always checks the editor's code: build it first, stay on step 1 if that fails.
  const goCheck = async () => { if (await s.checkPart()) setStep('check') }

  return (
    <div className="shell">
      <TopBar role={role} setRole={setRole} step={step} setStep={(st) => (st === 'check' ? goCheck() : setStep(st))}
        intentCount={s.intents.length} openIssues={s.report?.summary?.issue_count} stale={s.code !== s.builtCode} aiTotal={s.aiTotal}
        onKeys={() => setKeysOpen(true)} keysSet={!!(s.keys.llm || s.keys.cadena)} onGlossary={() => setGlossOpen(true)} />
      {glossOpen && <Glossary onClose={() => setGlossOpen(false)} />}
      <ProgressPopup s={s} />
      {keysOpen && <KeysDialog s={s} onClose={() => setKeysOpen(false)} />}
      {role === 'designer' && step === 'intent' && <IntentScreen s={s} goCheck={goCheck} />}
      {role === 'designer' && step === 'check' && <CheckScreen s={s} goIntent={() => setStep('intent')} />}
      {role === 'machinist' && <MachinistScreen s={s} />}
    </div>
  )
}
