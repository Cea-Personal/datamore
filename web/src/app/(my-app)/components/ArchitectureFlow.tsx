export default function ArchitectureFlow({
  title = 'How the pieces connect',
  steps,
  caption,
}: {
  title?: string
  steps: readonly string[]
  caption: string
}) {
  return (
    <section className="page-container py-16">
      <h2 className="text-headline-lg mb-4">{title}</h2>
      <p className="section-intro">{caption}</p>
      <ol className="architecture-flow">
        {steps.map((step) => (
          <li
            key={step}
            className="bg-surface-container-low border border-outline-variant rounded-xl p-6 text-body-md"
          >
            {step}
          </li>
        ))}
      </ol>
    </section>
  )
}
