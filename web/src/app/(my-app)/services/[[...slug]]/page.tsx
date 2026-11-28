import { withSocialMetadata } from '@data/site'
import type { Metadata } from 'next'
import Link from 'next/link'
import { notFound, permanentRedirect } from 'next/navigation'
import PageHero from '../../components/PageHero'
import CTA from '../../components/CTA'
import ServiceCapabilities from '../../components/ServiceCapabilities'
import ArchitectureFlow from '../../components/ArchitectureFlow'
import { PackagesSection } from '../../components/CommercialSections'
import { assessmentCTA } from '@data/v1'
import type { ServiceData } from '../../types/service'

const serviceFiles = {
  'data-foundations': () => import('@data/services/data-foundation.json'),
  'bi-analytics': () => import('@data/services/bi-analytics.json'),
  'systems-integration': () =>
    import('@data/services/systems-integration.json'),
}
const serviceInfo = {
  'data-foundations': {
    title: 'Data Foundations',
    description:
      'Build reliable pipelines, warehouse models and data quality checks for useful analytics and automation.',
    solution: 'data-analytics',
    steps: [
      'Business applications & databases',
      'Ingestion & validation',
      'Warehouse & dbt models',
      'Dashboards & downstream workflows',
    ],
  },
  'bi-analytics': {
    title: 'Analytics & Business Intelligence',
    description:
      'Turn agreed business metrics into reliable dashboards and scheduled reporting for your team.',
    solution: 'data-analytics',
    steps: [
      'Approved business data',
      'Shared metric definitions',
      'Reporting model & refresh checks',
      'Dashboards & decisions',
    ],
  },
  'systems-integration': {
    title: 'API & System Integration',
    description:
      'Connect business applications through APIs, webhooks and workflows with validation, retries and clear ownership.',
    solution: 'system-integration',
    steps: [
      'CRM, accounting or order system',
      'API, webhook or scheduled job',
      'Validation, mapping & retries',
      'Destination app & failure alerts',
    ],
  },
} as const
type Props = { params: Promise<{ slug?: string[] }> }
export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { slug } = await params
  const key = slug?.[0] as keyof typeof serviceInfo
  const info = Object.hasOwn(serviceInfo, key || '')
    ? serviceInfo[key]
    : undefined
  return withSocialMetadata({
    title: `${info?.title || 'Service Packages'} | Datamore`,
    description:
      info?.description ||
      'Explore clearly scoped data audits, automation, integration, analytics and managed service packages.',
    alternates: { canonical: info ? `/services/${key}` : '/services' },
  })
}
export default async function ServicePage({ params }: Props) {
  const { slug } = await params
  if (!slug?.length)
    return (
      <>
        <PageHero
          data={{
            title:
              'A clear next step.<br><span class="text-secondary">A useful deliverable.</span>',
            subtitle:
              'Start with a free discovery call, then choose a focused audit, implementation or managed support plan. Every paid engagement is quoted against an agreed scope.',
            badge: { label: 'Service Packages' },
            image: { alt: '', url: '' },
          }}
        />
        <PackagesSection />
        <CTA data={assessmentCTA} />
      </>
    )
  if (slug.length !== 1) notFound()
  if (slug[0] === 'ai-automation') permanentRedirect('/solutions/ai-automation')
  if (slug[0] === 'system-integration')
    permanentRedirect('/services/systems-integration')
  if (!Object.hasOwn(serviceFiles, slug[0])) notFound()
  const key = slug[0] as keyof typeof serviceFiles
  const data = (await serviceFiles[key]()).default as ServiceData & {
    tools: string[]
  }
  const info = serviceInfo[key]
  return (
    <>
      <PageHero
        data={{
          title: info.title,
          subtitle: info.description,
          badge: { label: 'Engineering capability' },
          image: { alt: '', url: '' },
          slug: { label: 'Free Data & AI Assessment', url: '/contact' },
        }}
      />
      <ServiceCapabilities
        data={data.capabilities || data.offerings || data.pillars || []}
      />
      <ArchitectureFlow
        steps={info.steps}
        caption="A reference flow to discuss during scoping. We adapt sources, access, quality checks and deployment to your requirements."
      />
      <section className="bg-surface-container-low py-16">
        <div className="page-container">
          <h2 className="text-headline-lg mb-4">Tools selected for the job</h2>
          <p className="section-intro">
            Platform choices, versions and responsibilities are confirmed in the
            implementation scope.
          </p>
          <ul className="flex flex-wrap gap-3">
            {data.tools
              .filter((t) => !t.toLowerCase().includes('and more'))
              .map((t) => (
                <li
                  key={t}
                  className="bg-white border border-outline-variant/40 rounded-lg px-4 py-3 text-body-md"
                >
                  {t}
                </li>
              ))}
          </ul>
        </div>
      </section>
      {key === 'systems-integration' && (
        <section className="page-container py-16">
          <h2 className="text-headline-lg mb-4">
            Practical integration patterns
          </h2>
          <div className="grid md:grid-cols-3 gap-gutter">
            {[
              'Sync customer and order records between your CRM and accounting platform.',
              'Load application and spreadsheet data into PostgreSQL for shared reporting.',
              'Use n8n to route approved documents between email, business apps and a review queue.',
            ].map((p) => (
              <p
                key={p}
                className="content-card text-body-lg text-on-surface-variant"
              >
                {p}
              </p>
            ))}
          </div>
          <p className="text-body-md text-on-surface-variant mt-6">
            Compatibility depends on your platform’s APIs, access permissions
            and subscription tier. We confirm those before implementation.
          </p>
        </section>
      )}
      <PackagesSection solution={info.solution} />
      <div className="page-container pb-16">
        <Link
          href={`/solutions/${info.solution}`}
          className="text-secondary text-label-md underline underline-offset-4"
        >
          Explore the business solution
        </Link>
      </div>
      <CTA data={assessmentCTA} />
    </>
  )
}
