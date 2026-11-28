'use client'
import { useState } from 'react'

export default function WorkflowExplorer({
  steps,
}: {
  steps: readonly string[]
}) {
  const [active, setActive] = useState(0)
  return (
    <div>
      <h4 className="text-label-lg mb-4">The approach</h4>
      <div
        role="group"
        aria-label="Choose an implementation step"
        className="flex flex-wrap gap-2 mb-4"
      >
        {steps.map((step, index) => (
          <button
            key={step}
            type="button"
            aria-pressed={active === index}
            onClick={() => setActive(index)}
            className={`px-3 py-2 border rounded-lg text-label-md ${active === index ? 'bg-secondary border-secondary text-white' : 'border-outline-variant text-secondary'}`}
          >
            Step {index + 1}
          </button>
        ))}
      </div>
      <p
        aria-live="polite"
        aria-atomic="true"
        className="text-body-md text-on-surface-variant"
      >
        {steps[active]}
      </p>
    </div>
  )
}
