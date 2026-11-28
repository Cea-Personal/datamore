import type { Metadata } from 'next'
import Link from 'next/link'
import { notFound, permanentRedirect } from 'next/navigation'
import { products, productAliases, assessmentLink } from '@data/commercial'
import { withSocialMetadata } from '@data/site'
import PageHero from '../../components/PageHero'

export const metadata: Metadata = withSocialMetadata({
  title: 'Products | Datamore',
  description:
    'Automation templates, AI agents and engineering kits in development at Datamore.',
  alternates: { canonical: '/products' },
})
export default async function ProductsPage({
  params,
}: {
  params: Promise<{ slug?: string[] }>
}) {
  const { slug } = await params
  if (slug?.length) {
    if (slug.length !== 1) notFound()
    const canonical = Object.hasOwn(productAliases, slug[0])
      ? productAliases[slug[0]]
      : slug[0]
    if (!products.some((product) => product.slug === canonical)) notFound()
    permanentRedirect(`/products#${canonical}`)
  }
  return (
    <>
      <PageHero
        data={{
          title: 'Products',
          subtitle: 'Reusable tools for data and automation work.',
          image: { alt: '', url: '' },
        }}
      />
      <section aria-label="Product catalogue" className="page-container pb-20">
        <p className="text-body-lg text-on-surface-variant max-w-2xl mb-10">
          <strong className="text-primary">In development.</strong> Published
          releases will include a demonstration, setup guide, price and licence
          before purchase.
        </p>
        <div className="grid md:grid-cols-3 gap-gutter">
          {products.map((product) => (
            <article
              id={product.slug}
              key={product.slug}
              className="content-card scroll-mt-8"
            >
              <span
                aria-hidden="true"
                className="material-symbols-outlined text-secondary mb-5"
              >
                {product.icon}
              </span>
              <h2 className="text-headline-md mb-4">{product.title}</h2>
              <p className="text-body-lg text-on-surface-variant">
                {product.description}
              </p>
            </article>
          ))}
        </div>
        <div className="border-t border-outline-variant mt-10 pt-8 flex flex-col md:flex-row gap-6 md:items-center md:justify-between">
          <div>
            <h2 className="text-headline-md mb-3">
              Have a product requirement?
            </h2>
            <p className="text-body-md text-on-surface-variant">
              Tell us which workflow or component your team needs.
            </p>
          </div>
          <Link
            href={assessmentLink('Product enquiry')}
            className="inline-block glassy-button text-white px-6 py-3 rounded-lg text-label-md shrink-0 self-start"
          >
            Ask about a product
          </Link>
        </div>
        <Link
          href="/licensing"
          className="inline-block mt-8 text-secondary text-label-md underline underline-offset-4"
        >
          Product licensing information
        </Link>
      </section>
    </>
  )
}
