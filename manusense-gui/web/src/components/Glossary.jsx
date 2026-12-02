// Plain words for the shop and checker terms (usability U8: Priya's jargon list).
const TERMS = [
  ['Internal (vertical) corner', 'An inside corner of a pocket or slot, seen from above. A round cutter can\'t make it sharp.'],
  ['Corner radius', 'How round an inside corner is. It must be a bit bigger than the cutter\'s radius, or the cutter has to stop and turn in the corner.'],
  ['Nearest standard tool radius', 'The radius of the shop\'s cutter that would finish this corner. "1.3 × tool radius" means 30 % rounder than that cutter.'],
  ['× hole diameter, × corner radius', 'A ratio, not mm: "depth 15 × hole diameter" is a hole 15 times deeper than it is wide.'],
  ['Must / recommended', 'The rule says shall (the shop can\'t make it reliably otherwise) or should (it costs more time or money).'],
  ['HIGH / MEDIUM', 'HIGH: fix before sending to the shop. MEDIUM: makeable, but cheaper or safer if changed.'],
  ['Unconfirmed', 'The checker isn\'t sure of the measurement, or the limit has no published source. Check it on the model or ask the shop.'],
  ['Shop limit', 'What this shop\'s machines and tools can do.'],
  ['Blind hole', 'A hole that doesn\'t go all the way through.'],
  ['Drill-tip bottom', 'The pointed bottom a drill leaves. A flat bottom needs an extra tool.'],
  ['Chatter', 'The tool vibrates and leaves a rough surface.'],
  ['Tool deflection', 'A long, thin cutter bends, so walls come out tapered or wavy.'],
  ['Chip evacuation', 'Getting the cut metal out of a deep hole or pocket.'],
  ['Reaming', 'Finishing a hole to an exact size.'],
  ['Gun drilling', 'Special, expensive drilling for very deep holes.'],
  ['Cavity, pocket, slot', 'A recess cut into the part: closed all round (pocket), or open at the ends (slot).'],
  ['Draft / walls sloping outward', 'Walls that lean outward. Milling makes straight walls; draft needs a special tool or more time.'],
  ['Undercut', 'A spot a straight cutter can\'t reach from any open side. Needs a special cutter, another setup, or a redesign.'],
  ['Feature orientation, at an angle', 'A face or hole that isn\'t along X, Y or Z: it needs the part tilted (an extra setup) or a 5-axis machine.'],
  ['Setup / clamp', 'Each time the part is clamped facing a new direction. Every setup adds time and cost.'],
  ['Programming', 'Writing the machine\'s cutting program. Paid once per job, so it matters most for one-offs.'],
  ['Stock', 'The block of material the part is cut from, a little bigger than the part.'],
  ['Deburring', 'Removing the sharp edges cutting leaves behind.'],
  ['Rev A', 'Your first version of this part; Before/After compares against it.'],
  ['Design-intent label', 'What must not change and why: Locked (never), ± Tolerance (only within it), Prefer (a trade-off), Free.'],
  ['Measurable / note only', 'A "measurable" label is about geometry the checker can measure (not enforced yet: check the part after a change); a "note only" label is passed to the machinist and the agent as text.'],
  ['Counterbore', 'A stepped hole that sinks a screw head.'],
  ['AI run cost', 'What the AI helper cost on your API key, only when you use it. Not part of the part\'s price.'],
]

export default function Glossary({ onClose }) {
  return (
    <div className="modal-back" onClick={onClose}>
      <div className="modal" role="dialog" aria-label="Glossary" onClick={(e) => e.stopPropagation()}>
        <h2>Glossary</h2>
        <dl className="gloss">{TERMS.map(([t, d]) => <div key={t}><dt>{t}</dt><dd>{d}</dd></div>)}</dl>
        <button className="btn" style={{ marginTop: 12 }} onClick={onClose}>Close</button>
      </div>
    </div>
  )
}
