import { assessmentCTA, assessmentLabel, solutions } from '@data/v1'
import { assessmentLink } from '@data/commercial'
import CTA from './CTA'
import PageHero from './PageHero'
import { SolutionCards } from './CommercialSections'
import SolutionUseCases from './SolutionUseCases'

export function SolutionsOverview() {
  return (
    <>
      <PageHero
        data={{
          title: 'Solutions',
          subtitle:
            'Choose the system or process your business needs to improve.',
          badge: { label: 'Data, AI & Automation' },
          image: { alt: '', url: '' },
        }}
      />
      <SolutionCards overview />
      <CTA data={assessmentCTA} />
    </>
  )
}
export function SolutionDetail({
  solution,
}: {
  solution: (typeof solutions)[number]
}) {
  return (
    <>
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{
          __html: JSON.stringify({
            '@context': 'https://schema.org',
            '@type': 'Service',
            name: solution.title,
            description: solution.description,
            url: `https://datamore.org/solutions/${solution.slug}`,
            provider: {
              '@type': 'Organization',
              name: 'Datamore',
              url: 'https://datamore.org',
            },
          }).replace(/</g, '\\u003c'),
        }}
      />
      <PageHero
        data={{
          title: solution.title,
          subtitle: solution.description,
          badge: { label: 'Solution', icon: solution.icon },
          image: { alt: '', url: '' },
          slug: { label: assessmentLabel, url: assessmentLink(solution.title) },
        }}
      />
      <section className="bg-surface-container-low py-16">
        <div className="page-container">
          <h2 className="text-headline-lg mb-6">What you get</h2>
          <ul className="grid md:grid-cols-2 gap-gutter">
            {solution.deliverables.map((item) => (
              <li
                key={item}
                className="flex items-start gap-3 text-body-lg text-on-surface-variant"
              >
                <span
                  aria-hidden="true"
                  className="material-symbols-outlined text-secondary mt-1 shrink-0"
                >
                  check_circle
                </span>
                <span>{item}</span>
              </li>
            ))}
          </ul>
        </div>
      </section>
      <SolutionUseCases solutionSlug={solution.slug} />
      <section aria-label="Technical details" className="page-container pb-16">
        <details
          id="technical-capabilities"
          className="border border-outline-variant rounded-xl scroll-mt-8"
        >
          <summary className="p-6 cursor-pointer text-headline-md">
            Technical details
          </summary>
          <div className="px-6 pb-6 space-y-8">
            {solution.technical.map((topic) => (
              <section id={topic.id} key={topic.id} className="scroll-mt-8">
                <h3 className="text-headline-md mb-3">{topic.title}</h3>
                <p className="text-body-lg text-on-surface-variant">
                  {topic.description}
                </p>
              </section>
            ))}
            {solution.tools.length > 0 && (
              <div>
                <h3 className="text-label-lg mb-4">Relevant tools</h3>
                <ul className="flex flex-wrap gap-2">
                  {solution.tools.map((tool) => (
                    <li
                      key={tool}
                      className="bg-surface-container-low rounded-lg px-3 py-2 text-label-md"
                    >
                      {tool}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        </details>
      </section>
      <CTA data={assessmentCTA} topic={solution.title} />
    </>
  )
}
