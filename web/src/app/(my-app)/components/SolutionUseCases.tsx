import { solutionUseCases } from '@data/v1'
import WorkflowExplorer from './WorkflowExplorer'

export default function SolutionUseCases({
  solutionSlug,
}: {
  solutionSlug: string
}) {
  const cases = solutionUseCases.filter(
    (item) => item.solutionSlug === solutionSlug,
  )
  return (
    <section
      id="use-cases"
      aria-labelledby="use-cases-title"
      className="page-container py-16 md:py-20 scroll-mt-8"
    >
      <h2 id="use-cases-title" className="text-headline-lg mb-8">
        Use cases
      </h2>
      <div className="grid md:grid-cols-2 items-start gap-gutter">
        {cases.map((item) => (
          <article
            id={`use-case-${item.slug}`}
            key={item.slug}
            className="content-card scroll-mt-8"
          >
            {item.aliases?.map((alias) => (
              <span
                id={`use-case-${alias}`}
                key={alias}
                className="block scroll-mt-8"
              />
            ))}
            <h3 className="text-headline-md mb-4">{item.title}</h3>
            <p className="text-body-lg text-on-surface-variant mb-6">
              {item.problem}
            </p>
            <details className="border-t border-outline-variant pt-5">
              <summary className="text-secondary text-label-md cursor-pointer">
                Approach & evaluation
              </summary>
              <div className="pt-6 space-y-6">
                {item.interactive ? (
                  <WorkflowExplorer steps={item.approach} />
                ) : (
                  <div>
                    <h4 className="text-label-lg mb-4">The approach</h4>
                    <ol className="list-decimal pl-5 space-y-3 text-body-md text-on-surface-variant">
                      {item.approach.map((step) => (
                        <li key={step}>{step}</li>
                      ))}
                    </ol>
                  </div>
                )}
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
