import { withSocialMetadata } from '@data/site'
import type { Metadata } from 'next'
import Link from 'next/link'
import { notFound } from 'next/navigation'
import { practicalInsights } from '@data/public-insights'
import PageHero from '../../components/PageHero'
import CTA from '../../components/CTA'
import { assessmentCTA } from '@data/v1'

type Props = { params: Promise<{ slug?: string[] }> }
export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { slug } = await params
  const guide = practicalInsights.find((i) => i.slug === slug?.[0])
  return withSocialMetadata({
    title: `${guide?.title || 'Resources & Engineering Guides'} | Datamore`,
    description:
      guide?.summary ||
      'Practical guides to business metrics, responsible AI workflows and modern data engineering.',
    alternates: {
      canonical: guide ? `/resources/${guide.slug}` : '/resources',
    },
  })
}
export default async function ResourcesPage({ params }: Props) {
  const { slug } = await params
  if (slug?.length) {
    const guide = practicalInsights.find((i) => i.slug === slug[0])
    if (slug.length !== 1 || !guide) notFound()
    return (
      <>
        <PageHero
          data={{
            title: guide.title,
            subtitle: guide.summary,
            badge: { label: guide.category },
            image: { alt: '', url: '' },
          }}
        />
        <article className="reading-container pb-20">
          <Link
            href="/resources"
            className="text-label-md text-secondary underline underline-offset-4"
          >
            All resources
          </Link>
          <p className="text-label-md text-on-surface-variant mt-6 mb-10">
            Datamore · Practical guide
          </p>
          <div className="space-y-6">
            {guide.sections.map((s, i) =>
              s.type === 'heading' ? (
                <h2 key={i} className="text-headline-md pt-6">
                  {s.content}
                </h2>
              ) : (
                <p key={i} className="text-body-lg text-on-surface-variant">
                  {s.content}
                </p>
              ),
            )}
          </div>
        </article>
        <CTA data={assessmentCTA} />
      </>
    )
  }
  return (
    <>
      <PageHero
        data={{
          title: 'Practical ideas for better systems',
          subtitle:
            'Engineering guides to help you ask better questions, scope the right work and build systems your team can use.',
          badge: { label: 'Resources' },
          image: { alt: '', url: '' },
        }}
      />
      <section className="page-container pb-20">
        <div className="grid md:grid-cols-3 gap-gutter">
          {practicalInsights.map((g) => (
            <article key={g.slug} className="content-card flex flex-col">
              <p className="eyebrow">{g.category}</p>
              <h2 className="text-headline-md mb-4">{g.title}</h2>
              <p className="text-body-md text-on-surface-variant mb-8">
                {g.summary}
              </p>
              <Link
                href={`/resources/${g.slug}`}
                className="text-secondary text-label-md hover:underline mt-auto"
              >
                Read the guide
              </Link>
            </article>
          ))}
        </div>
      </section>
      <CTA data={assessmentCTA} />
    </>
  )
}
