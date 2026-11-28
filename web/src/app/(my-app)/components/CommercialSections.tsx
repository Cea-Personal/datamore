import Link from 'next/link'
import {
  assessmentLink,
  products,
  servicePackages,
  technologyGroups,
} from '@data/commercial'

const pillars = [
  {
    title: 'Services',
    icon: 'handyman',
    description:
      'Data engineering, analytics and integration built around a clear business outcome.',
    href: '/services',
    label: 'Explore service packages',
  },
  {
    title: 'Products',
    icon: 'widgets',
    description:
      'A growing catalogue of workflow templates and AI agent packages for repeatable work.',
    href: '/products',
    label: 'Explore the catalogue',
  },
  {
    title: 'Accelerators',
    icon: 'deployed_code',
    description:
      'Reusable engineering components and starting architectures, with customization when needed.',
    href: '/products/solution-accelerators',
    label: 'Explore accelerators',
  },
]
export function BusinessPillars() {
  return (
    <section className="bg-surface-container-low py-16 md:py-20">
      <div className="page-container">
        <p className="eyebrow">Data, AI & Automation</p>
        <h2 className="text-headline-lg mb-4">
          Expertise for today. Building blocks for what comes next.
        </h2>
        <p className="section-intro">
          From a focused implementation to reusable tools and ongoing support,
          choose a starting point that fits your business.
        </p>
        <div className="grid md:grid-cols-3 gap-gutter">
          {pillars.map((item) => (
            <article key={item.title} className="content-card">
              <span
                aria-hidden="true"
                className="material-symbols-outlined text-secondary mb-6"
              >
                {item.icon}
              </span>
              <h3 className="text-headline-md mb-3">{item.title}</h3>
              <p className="text-body-md text-on-surface-variant mb-6">
                {item.description}
              </p>
              <Link
                href={item.href}
                className="text-secondary text-label-md hover:underline"
              >
                {item.label}
              </Link>
            </article>
          ))}
        </div>
      </div>
    </section>
  )
}
export function PackagesSection({
  solution,
  featured = false,
}: {
  solution?: string
  featured?: boolean
}) {
  const items = featured
    ? servicePackages.filter((item) =>
        [
          'data-automation-audit',
          'workflow-automation',
          'managed-data-automation',
        ].includes(item.id),
      )
    : servicePackages.filter(
        (item) =>
          !solution || item.solution === solution || item.solution === 'all',
      )
  return (
    <section id="packages" className="page-container py-16 md:py-20">
      <p className="eyebrow">Clear scope. Useful deliverables.</p>
      <h2 className="text-headline-lg mb-4">Start with the right engagement</h2>
      <p className="section-intro">
        The first conversation is free. For paid work, we agree on deliverables,
        timeline, price and support before you commit.
      </p>
      <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-gutter">
        {items.map((item) => (
          <article
            id={item.id}
            key={item.id}
            className="content-card flex flex-col scroll-mt-8"
          >
            <p className="text-label-md text-secondary mb-4">{item.price}</p>
            <h3 className="text-headline-md mb-3">{item.title}</h3>
            <p className="text-body-md text-on-surface-variant mb-6">
              {item.description}
            </p>
            <ul className="list-disc pl-5 space-y-2 text-body-md text-on-surface-variant mb-8">
              {item.deliverables.map((d) => (
                <li key={d}>{d}</li>
              ))}
            </ul>
            <Link
              href={assessmentLink(item.title)}
              className="text-secondary text-label-md hover:underline mt-auto"
            >
              {item.id === 'discovery'
                ? 'Arrange a discovery call'
                : 'Discuss this package'}
            </Link>
          </article>
        ))}
      </div>
      {featured && (
        <Link
          href="/services"
          className="inline-block mt-8 text-secondary text-label-md underline underline-offset-4"
        >
          View all service packages
        </Link>
      )}
    </section>
  )
}
export function ProductPreview() {
  return (
    <section className="bg-surface-container-low py-16 md:py-20">
      <div className="page-container">
        <p className="eyebrow">Reusable by design</p>
        <h2 className="text-headline-lg mb-4">
          Build once. Put it to work again.
        </h2>
        <p className="section-intro">
          Explore the product catalogue in development: automation templates, AI
          skills and engineering components. Need a solution now? We can scope a
          tailored implementation.
        </p>
        <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-gutter">
          {products.map((p) => (
            <article key={p.slug} className="content-card">
              <span
                aria-hidden="true"
                className="material-symbols-outlined text-secondary mb-5"
              >
                {p.icon}
              </span>
              <p className="text-label-md text-on-surface-variant mb-3">
                In development
              </p>
              <h3 className="text-headline-md mb-3">{p.title}</h3>
              <p className="text-body-md text-on-surface-variant mb-5">
                {p.description}
              </p>
              <Link
                href={`/products/${p.slug}`}
                className="text-secondary text-label-md hover:underline"
              >
                Explore {p.title.toLowerCase()}
              </Link>
            </article>
          ))}
        </div>
      </div>
    </section>
  )
}
export function TechnologySection() {
  return (
    <section className="bg-surface-container-low py-16 md:py-20">
      <div className="page-container">
        <p className="eyebrow">Engineering that fits your systems</p>
        <h2 className="text-headline-lg mb-4">
          A practical technology toolkit
        </h2>
        <p className="section-intro">
          We select tools for your requirements, existing environment and
          operating budget. The final stack and supported versions are agreed
          for each engagement.
        </p>
        <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-gutter">
          {technologyGroups.map((g) => (
            <div key={g.title}>
              <h3 className="text-headline-md mb-5">{g.title}</h3>
              <ul className="flex flex-wrap gap-2">
                {g.tools.map((t) => (
                  <li
                    key={t}
                    className="bg-white border border-outline-variant/40 px-3 py-2 rounded-lg text-label-md"
                  >
                    {t}
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </div>
    </section>
  )
}
