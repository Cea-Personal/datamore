import { withSocialMetadata } from '@data/site'
import type { Metadata } from 'next'
import Link from 'next/link'
import { notFound } from 'next/navigation'
import { products, servicePackages, assessmentLink } from '@data/commercial'
import PageHero from '../../components/PageHero'
import CTA from '../../components/CTA'
import { assessmentCTA } from '@data/v1'

type Props = { params: Promise<{ slug?: string[] }> }
export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { slug } = await params
  const product = products.find((p) => p.slug === slug?.[0])
  return withSocialMetadata({
    title: `${product?.title || 'Products & Accelerators'} | Datamore`,
    description:
      product?.description ||
      'Explore Datamore’s automation templates, AI agent packages, data engineering kits and solution accelerators in development.',
    alternates: {
      canonical: product ? `/products/${product.slug}` : '/products',
    },
  })
}
export default async function ProductsPage({ params }: Props) {
  const { slug } = await params
  if (slug?.length) {
    const product = products.find((p) => p.slug === slug[0])
    if (slug.length !== 1 || !product) notFound()
    const service = servicePackages.find((p) => p.id === product.service)!
    return (
      <>
        <PageHero
          data={{
            title: product.title,
            subtitle: product.description,
            badge: { label: 'In development', icon: product.icon },
            image: { alt: '', url: '' },
          }}
        />
        <article className="page-container pb-20">
          <Link
            href="/products"
            className="text-label-md text-secondary underline underline-offset-4"
          >
            All products
          </Link>
          <div className="grid lg:grid-cols-3 gap-10 mt-10">
            <div className="lg:col-span-2 space-y-10">
              <section>
                <h2 className="text-headline-lg mb-4">
                  The problem it addresses
                </h2>
                <p className="text-body-lg text-on-surface-variant">
                  {product.problem}
                </p>
              </section>
              <section>
                <h2 className="text-headline-lg mb-4">
                  Planned package contents
                </h2>
                <ul className="list-disc pl-5 space-y-3 text-body-lg text-on-surface-variant">
                  {product.includes.map((i) => (
                    <li key={i}>{i}</li>
                  ))}
                </ul>
              </section>
              <section>
                <h2 className="text-headline-lg mb-4">Setup at a glance</h2>
                <ol className="list-decimal pl-6 space-y-3 text-body-lg text-on-surface-variant">
                  {product.setup.map((i) => (
                    <li key={i}>{i}</li>
                  ))}
                </ol>
                <p className="text-body-md text-on-surface-variant mt-4">
                  Release-specific instructions, supported versions and
                  demonstrations will accompany published packages.
                </p>
              </section>
              <section>
                <h2 className="text-headline-lg mb-4">Licensing & support</h2>
                <p className="text-body-lg text-on-surface-variant">
                  Each release will specify its permitted uses, redistribution
                  terms, support and update policy before purchase.
                  Customization and managed operation can be scoped separately.
                </p>
                <Link
                  href="/licensing"
                  className="inline-block mt-4 text-secondary underline underline-offset-4"
                >
                  Read our licensing approach
                </Link>
              </section>
            </div>
            <aside className="content-card h-fit space-y-6">
              <div>
                <h2 className="text-headline-md mb-3">Product status</h2>
                <p className="text-body-md text-on-surface-variant">
                  In development. Downloads, demonstrations, pricing and
                  marketplace links will be added when a release is published.
                </p>
              </div>
              <div>
                <h3 className="text-label-lg mb-3">Planned technologies</h3>
                <ul className="space-y-2 text-body-md text-on-surface-variant">
                  {product.technologies.map((t) => (
                    <li key={t}>{t}</li>
                  ))}
                </ul>
              </div>
              <div>
                <h3 className="text-headline-md mb-3">Need this sooner?</h3>
                <p className="text-body-md text-on-surface-variant mb-5">
                  Discuss a tailored {service.title.toLowerCase()} engagement
                  for your systems.
                </p>
                <Link
                  href={assessmentLink(service.title)}
                  className="inline-block glassy-button text-white px-5 py-3 rounded-lg text-label-md"
                >
                  Discuss your requirements
                </Link>
              </div>
            </aside>
          </div>
        </article>
      </>
    )
  }
  return (
    <>
      <PageHero
        data={{
          title:
            'Useful building blocks.<br><span class="text-secondary">Less starting from scratch.</span>',
          subtitle:
            'Workflow templates, AI agent packages and engineering accelerators designed to make useful technology repeatable.',
          badge: { label: 'Products & Accelerators' },
          image: { alt: '', url: '' },
        }}
      />
      <section className="page-container pb-20">
        <div className="flex flex-col md:flex-row gap-6 md:items-center justify-between mb-10 border-y border-outline-variant py-6">
          <p className="text-body-md text-on-surface-variant max-w-2xl">
            Our catalogue is in development. Published releases will link to
            their marketplace listings, demonstrations, setup guides and licence
            terms.
          </p>
          <Link
            href="/contact?service=Product%20enquiry"
            className="text-secondary text-label-md hover:underline shrink-0"
          >
            Discuss a product requirement
          </Link>
        </div>
        <div className="grid md:grid-cols-2 gap-gutter">
          {products.map((p) => (
            <article key={p.slug} className="content-card">
              <div className="flex gap-4 justify-between items-start mb-6">
                <span
                  aria-hidden="true"
                  className="material-symbols-outlined text-secondary text-3xl"
                >
                  {p.icon}
                </span>
                <span className="text-label-md bg-surface-container-low px-3 py-2 rounded-full">
                  In development
                </span>
              </div>
              <h2 className="text-headline-md mb-4">{p.title}</h2>
              <p className="text-body-lg text-on-surface-variant mb-6">
                {p.description}
              </p>
              <p className="text-label-md text-on-surface-variant mb-6">
                {p.technologies.join(' · ')}
              </p>
              <Link
                href={`/products/${p.slug}`}
                className="text-label-md text-secondary hover:underline"
              >
                Explore {p.title.toLowerCase()}
              </Link>
            </article>
          ))}
        </div>
      </section>
      <CTA data={assessmentCTA} />
    </>
  )
}
