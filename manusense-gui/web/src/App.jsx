import { useState } from 'react'
import { RoleScreen, TopBar } from './components/Chrome'
import IntentScreen from './components/IntentScreen'
import CheckScreen from './components/CheckScreen'
import MachinistScreen from './components/MachinistScreen'
import { useManuSense } from './lib/useManuSense'

export default function App() {
  const s = useManuSense()
  const [role, setRole] = useState(null)          // null = start screen
  const [step, setStep] = useState('intent')      // designer: 'intent' | 'check'

  if (!role) return <RoleScreen onPick={setRole} />

  return (
    <div className="shell">
      <TopBar role={role} setRole={setRole} step={step} setStep={setStep}
        intentCount={s.intents.length} openIssues={s.report?.summary?.issue_count} aiTotal={s.aiTotal} />
      {role === 'designer' && step === 'intent' && <IntentScreen s={s} goCheck={() => setStep('check')} />}
      {role === 'designer' && step === 'check' && <CheckScreen s={s} goIntent={() => setStep('intent')} />}
      {role === 'machinist' && <MachinistScreen s={s} />}
    </div>
  )
}
