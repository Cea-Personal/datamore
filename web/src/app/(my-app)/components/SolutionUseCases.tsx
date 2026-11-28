import { solutionUseCases } from '@data/v1'

export default function SolutionUseCases({
  solutionSlug,
}: {
  solutionSlug: string
}) {
  const cases = solutionUseCases.filter(
    (item) => item.solutionSlug === solutionSlug,
  )
  if (!cases.length) return null
  return (
    <section
      id="use-cases"
      aria-labelledby="use-cases-title"
      className="page-container py-16 md:py-20 scroll-mt-8"
    >
      <p className="eyebrow">Practical applications</p>
      <h2 id="use-cases-title" className="text-headline-lg mb-4">
        Use cases
      </h2>
      <p className="section-intro">
        Explore the business problems this solution can address, the
        implementation approach and the measures to agree before delivery.
      </p>
      <div className="grid md:grid-cols-2 items-start gap-gutter">
        {cases.map((item) => (
          <article
            id={`use-case-${item.slug}`}
            key={item.slug}
            className="content-card scroll-mt-8"
          >
            <h3 className="text-headline-md mb-4">{item.title}</h3>
            <p className="text-body-lg text-on-surface-variant mb-6">
              {item.problem}
            </p>
            <details className="border-t border-outline-variant pt-5">
              <summary className="text-secondary text-label-md cursor-pointer">
                Approach & evaluation
              </summary>
              <div className="pt-6 space-y-6">
                <div>
                  <h4 className="text-label-lg mb-4">The approach</h4>
                  <ol className="list-decimal pl-5 space-y-3 text-body-md text-on-surface-variant">
                    {item.approach.map((step) => (
                      <li key={step}>{step}</li>
                    ))}
                  </ol>
                </div>
                <div className="bg-surface-container-low p-5 rounded-lg">
                  <h4 className="text-label-lg mb-3">What to measure</h4>
                  <p className="text-body-md text-on-surface-variant">
                    {item.evaluation}
                  </p>
                </div>
              </div>
            </details>
          </article>
        ))}
      </div>
    </section>
  )
}
