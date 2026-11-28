import Link from 'next/link'
import { solutions } from '@data/v1'

export function SolutionCards({ overview = false }: { overview?: boolean }) {
  const CardHeading = overview ? 'h2' : 'h3'
  return (
    <section
      className={`page-container ${overview ? 'pb-20' : 'py-16 md:py-20'}`}
      aria-label="Solutions"
    >
      {!overview && (
        <h2 className="text-headline-lg mb-10">Solutions for your business</h2>
      )}
      <div className="grid md:grid-cols-2 gap-gutter">
        {solutions.map((solution) => (
          <article
            id={solution.slug}
            key={solution.slug}
            className="content-card"
          >
            {solution.slug === 'managed-services' && (
              <span id="managed-data-automation" />
            )}
            <span
              aria-hidden="true"
              className="material-symbols-outlined text-secondary mb-5"
            >
              {solution.icon}
            </span>
            <CardHeading className="text-headline-md mb-3">
              {solution.title}
            </CardHeading>
            <p className="text-body-lg text-on-surface-variant mb-6">
              {solution.description}
            </p>
            <Link
              href={`/solutions/${solution.slug}`}
              className="text-secondary text-label-md hover:underline"
            >
              Explore {solution.title.toLowerCase()}
            </Link>
          </article>
        ))}
      </div>
    </section>
  )
}
export function ProductPreview() {
  return (
    <section className="bg-surface-container-low py-16 md:py-20">
      <div className="page-container flex flex-col md:flex-row gap-8 md:items-center md:justify-between">
        <div className="max-w-2xl">
          <h2 className="text-headline-lg mb-4">Products in development</h2>
          <p className="text-body-lg text-on-surface-variant">
            Automation templates, AI skills and engineering kits for teams that
            want a reusable starting point.
          </p>
        </div>
        <Link
          href="/products"
          className="text-secondary text-label-md underline underline-offset-4 shrink-0"
        >
          Explore products
        </Link>
      </div>
    </section>
  )
}
