import Link from 'next/link'
import { assessmentLabel } from '@data/v1'
import { assessmentLink } from '@data/commercial'

export default function CTA({
  data,
  topic,
}: {
  data: { title: string; subtitle: string }
  topic?: string
}) {
  return (
    <section className="bg-surface-container-low py-16 md:py-20">
      <div className="page-container text-center">
        <h2 className="text-headline-lg mb-4">{data.title}</h2>
        <p className="text-body-lg text-on-surface-variant max-w-2xl mx-auto mb-8">
          {data.subtitle}
        </p>
        <Link
          href={topic ? assessmentLink(topic) : '/contact'}
          className="inline-block glassy-button text-white px-8 py-4 rounded-lg text-label-md"
        >
          {assessmentLabel}
        </Link>
      </div>
    </section>
  )
}
