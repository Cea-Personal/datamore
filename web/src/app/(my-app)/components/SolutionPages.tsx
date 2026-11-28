import Link from 'next/link'
import { PackagesSection, TechnologySection } from './CommercialSections'
import WorkflowExplorer from './WorkflowExplorer'
import ArchitectureFlow from './ArchitectureFlow'
import LandingData from '@data/landing.json'
import AIData from '@data/services/ai-automation.json'
import { assessmentCTA, solutions } from '@data/v1'
import CTA from './CTA'
import PageHero from './PageHero'
import WhatWeDo from './WhatWeDo'
import HowWeDoIt from './HowWeDoIt'
import ServiceCapabilities from './ServiceCapabilities'
import SolutionUseCases from './SolutionUseCases'

export function SolutionsOverview() {
  return (
    <>
      <PageHero
        data={{
          title: 'Better visibility. Less manual work.',
          subtitle:
            'Connected data, practical automation and dependable operations for growing organizations. Start with the business problem and build the right scope.',
          badge: { label: 'Solutions' },
          image: { alt: '', url: '' },
        }}
      />
      <WhatWeDo data={LandingData.whatWeDo} />
      <section className="page-container pb-16">
        <div className="grid md:grid-cols-2 gap-gutter">
          {solutions.slice(2).map((s) => (
            <article key={s.slug} className="content-card">
              <h2 className="text-headline-md mb-4">{s.title}</h2>
              <p className="text-body-lg text-on-surface-variant mb-6">
                {s.description}
              </p>
              <Link
                href={`/solutions/${s.slug}`}
                className="text-label-md text-secondary hover:underline"
              >
                Explore {s.title.toLowerCase()}
              </Link>
            </article>
          ))}
        </div>
      </section>
      <PackagesSection featured />
      <HowWeDoIt data={LandingData.howWeDoIt} />
      <TechnologySection />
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
          }).replace(/</g, '\u003c'),
        }}
      />
      <PageHero
        data={{
          title: solution.title,
          subtitle: solution.description,
          badge: { label: 'Solution', icon: solution.icon },
          image: { alt: '', url: '' },
          slug: { label: 'Free Data & AI Assessment', url: '/contact' },
        }}
      />
      <section className="bg-surface-container-low py-16">
        <div className="max-w-container-max mx-auto px-margin-mobile md:px-margin-desktop grid md:grid-cols-2 gap-12">
          <div>
            <h2 className="text-headline-lg mb-4">The problem</h2>
            <p className="text-body-lg text-on-surface-variant">
              {solution.problem}
            </p>
          </div>
          <div>
            <h2 className="text-headline-lg mb-4">What we help you achieve</h2>
            <ul className="list-disc pl-5 space-y-3 text-body-md text-on-surface-variant">
              {solution.outcomes.map((outcome) => (
                <li key={outcome}>{outcome}</li>
              ))}
            </ul>
          </div>
        </div>
      </section>
      <SolutionUseCases solutionSlug={solution.slug} />
      {solution.slug === 'ai-automation' && <WorkflowExplorer />}
      {solution.slug === 'system-integration' && (
        <ArchitectureFlow
          steps={[
            'CRM or order system',
            'Authenticated API or webhook',
            'Validation, mapping & retries',
            'Finance, reporting or operations',
          ]}
          caption="An integration flow starts with agreed ownership and permissions. Choose the source, map the data and make failures visible before connecting the next system."
        />
      )}
      <PackagesSection solution={solution.slug} />
      <HowWeDoIt
        data={{
          title: 'From the current process to a useful system',
          steps: solution.steps.map((title, index) => ({
            number: String(index + 1),
            title,
            description: '',
          })),
        }}
      />
      <section
        id="technical-capabilities"
        className="max-w-container-max mx-auto px-margin-mobile md:px-margin-desktop py-16"
      >
        <h2 className="text-headline-lg mb-4">
          Capabilities behind the solution
        </h2>
        <p className="text-body-lg text-on-surface-variant mb-6 max-w-2xl">
          Data foundations, analytics, AI and integration remain part of the
          work. We choose what is needed for the agreed outcome.
        </p>
        <div className="flex flex-wrap gap-4">
          {solution.capabilities.map((capability) => (
            <Link
              key={capability.href}
              href={capability.href}
              className="text-secondary text-label-md underline underline-offset-4"
            >
              {capability.label}
            </Link>
          ))}
        </div>
        {solution.slug === 'ai-automation' && (
          <details className="mt-8 border border-outline-variant rounded-xl">
            <summary className="p-6 text-label-lg cursor-pointer">
              Explore AI implementation capabilities
            </summary>
            <ServiceCapabilities data={AIData.capabilities} />
          </details>
        )}
      </section>
      <TechnologySection />
      <CTA data={assessmentCTA} />
    </>
  )
}
