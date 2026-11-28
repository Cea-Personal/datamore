'use client'
import { useState } from 'react'
const workflows = [
  {
    title: 'Invoice processing',
    input: 'An invoice arrives in a shared inbox.',
    steps: [
      'Extract the supplier, amount and invoice reference.',
      'Validate required fields and flag possible duplicates.',
      'Route the draft to the finance team for approval.',
      'Write the approved record to the accounting system.',
    ],
    check: 'Uncertain fields and payment approval stay with a person.',
  },
  {
    title: 'Knowledge search',
    input: 'A colleague asks a question about an internal policy.',
    steps: [
      'Check the user’s access to approved documents.',
      'Retrieve passages relevant to the question.',
      'Draft an answer with references to the source passages.',
      'Escalate when sources are missing or conflicting.',
    ],
    check: 'Users can verify sources; the assistant can decline to answer.',
  },
  {
    title: 'Sales handover',
    input: 'A qualified enquiry enters the CRM.',
    steps: [
      'Validate the contact and check for an existing record.',
      'Summarize the stated requirements for the account owner.',
      'Prepare a follow-up task and a draft response.',
      'Ask the owner to review before sending the response.',
    ],
    check: 'No external message is sent without the owner’s approval.',
  },
]
export default function WorkflowExplorer() {
  const [active, setActive] = useState(0)
  const item = workflows[active]
  return (
    <section className="page-container py-16">
      <p className="eyebrow">Explore a workflow</p>
      <h2 className="text-headline-lg mb-4">
        See where automation helps—and where people decide
      </h2>
      <p className="section-intro">
        Choose a process to explore its trigger, checks and handover. This
        walkthrough uses sample steps and sends no data to external systems.
      </p>
      <div
        className="flex flex-wrap gap-3 mb-8"
        role="group"
        aria-label="Choose a workflow"
      >
        {workflows.map((w, i) => (
          <button
            key={w.title}
            type="button"
            aria-pressed={active === i}
            onClick={() => setActive(i)}
            className={`px-5 py-3 rounded-lg border text-label-md ${active === i ? 'bg-secondary text-white border-secondary' : 'border-outline-variant bg-white text-secondary'}`}
          >
            {w.title}
          </button>
        ))}
      </div>
      <div className="content-card" aria-live="polite" aria-atomic="true">
        <h3 className="text-headline-md mb-3">{item.title}</h3>
        <p className="text-body-lg text-on-surface-variant mb-8">
          {item.input}
        </p>
        <ol className="grid sm:grid-cols-2 lg:grid-cols-4 gap-gutter">
          {item.steps.map((step) => (
            <li
              key={step}
              className="bg-surface-container-low rounded-lg p-5 text-body-md"
            >
              {step}
            </li>
          ))}
        </ol>
        <p className="text-body-md text-secondary border-t border-outline-variant mt-8 pt-6">
          {item.check}
        </p>
      </div>
    </section>
  )
}
