import { withSocialMetadata } from '@data/site'
import type { Metadata } from 'next'
import Link from 'next/link'
import PolicyPage from '../components/PolicyPage'
export const metadata: Metadata = withSocialMetadata({
  title: 'Product Licensing | Datamore',
  description:
    'How Datamore will specify licence terms, requirements, support and marketplace conditions for published software and templates.',
  alternates: { canonical: '/licensing' },
})
export default function LicensingPage() {
  return (
    <PolicyPage
      title="Product Licensing"
      intro="Clear permissions are part of a useful product. This page explains our licensing approach; the licence supplied with a published release governs that product."
    >
      <section>
        <h2>Current catalogue status</h2>
        <p>
          The <Link href="/products">product catalogue</Link> is in development.
          No purchase, download, price or software licence is offered for those
          entries yet.
        </p>
      </section>
      <section>
        <h2>Before you purchase</h2>
        <p>
          Each published listing will identify its version, supported
          technologies, required third-party accounts, price, licence and setup
          guide. Licence terms will explain permitted use, number of users or
          deployments where relevant, modification and redistribution rights,
          and any commercial-use restrictions.
        </p>
      </section>
      <section>
        <h2>Dependencies & marketplace terms</h2>
        <p>
          Open-source and third-party components keep their respective licences.
          You are responsible for any required platform subscription, model
          usage or infrastructure charges unless the listing says otherwise. The
          external marketplace handles purchases under its terms, including
          applicable payment and refund rules.
        </p>
      </section>
      <section>
        <h2>Customization, support & updates</h2>
        <p>
          A reusable package does not automatically include installation,
          customization, ongoing hosting or maintenance. Any included updates
          and support period will be stated in the listing. We can scope
          implementation and managed support separately.
        </p>
      </section>
      <section>
        <h2>Client work & reusable components</h2>
        <p>
          For commissioned work, the written agreement specifies ownership of
          deliverables and rights to any pre-existing components. Contact{' '}
          <a href="mailto:contact@datamore.org?subject=Product%20licensing">
            contact@datamore.org
          </a>{' '}
          for licensing or procurement questions.
        </p>
      </section>
    </PolicyPage>
  )
}
