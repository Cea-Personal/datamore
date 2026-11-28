import { withSocialMetadata } from '@data/site'
import type { Metadata } from 'next'
import Link from 'next/link'
import PolicyPage from '../components/PolicyPage'
export const metadata: Metadata = withSocialMetadata({
  title: 'Terms of Use | Datamore',
  description:
    'Terms covering Datamore’s website, service quotations, software licensing and third-party platforms.',
  alternates: { canonical: '/terms' },
})
export default function TermsPage() {
  return (
    <PolicyPage
      title="Terms of Use"
      intro="These terms apply to the public Datamore website. A signed proposal, service agreement, product licence or data processing agreement sets the terms for a specific engagement or purchase."
    >
      <section>
        <h2>Datamore & contacting us</h2>
        <p>
          Datamore operates from Kigali, Rwanda. Contact{' '}
          <a href="mailto:contact@datamore.org">contact@datamore.org</a> for
          website, product or contract enquiries. The contracting entity,
          registration details and invoicing address must be identified in a
          proposal or purchase agreement before an engagement begins.
        </p>
      </section>
      <section>
        <h2>Website information & acceptable use</h2>
        <p>
          Our pages describe services, approaches and product plans. They are
          invitations to discuss requirements, rather than a binding offer or a
          promise of a particular business result. Do not use this site
          unlawfully, submit malicious content, disrupt its operation or attempt
          unauthorized access.
        </p>
      </section>
      <section>
        <h2>Scope, quotations & payment</h2>
        <p>
          The initial assessment conversation is free. Paid work requires
          agreement on scope, deliverables, acceptance criteria, price,
          currency, taxes, payment schedule and responsibilities. Managed
          services require agreed coverage, response expectations and
          exclusions. No payment is collected through the assessment form.
        </p>
        <p>
          Changes to scope, third-party subscriptions and ongoing support must
          be agreed separately. A website enquiry does not commit either party
          to deliver or purchase services.
        </p>
      </section>
      <section>
        <h2>Products & licensing</h2>
        <p>
          A product marked “In development” is not available for purchase or
          download. A published product will identify the applicable licence,
          requirements, price and marketplace before purchase. Third-party
          marketplace terms may also apply.
        </p>
        <p>
          Website access gives no licence to redistribute software, templates or
          other protected materials. Open-source components retain their own
          licence terms. See <Link href="/licensing">Product Licensing</Link>{' '}
          for more information.
        </p>
      </section>
      <section>
        <h2>Intellectual property & client deliverables</h2>
        <p>
          Datamore and its licensors retain rights in website content and
          pre-existing reusable components. A client agreement defines ownership
          or licensing of project deliverables and any rights to supporting
          components. Your own data and materials remain subject to your rights
          and the agreed processing instructions.
        </p>
      </section>
      <section>
        <h2>Cancellations, refunds & support</h2>
        <p>
          For services, cancellation rights, completed work, committed costs,
          refunds and any support period must be set out in the written
          agreement. For marketplace purchases, review the listing’s refund
          policy and marketplace rules before purchase. These terms do not
          remove rights that applicable law makes mandatory.
        </p>
        <p>
          Maintenance, updates and support are included only when the relevant
          contract or product listing says so. No round-the-clock support or
          service-level guarantee is implied by the website.
        </p>
      </section>
      <section>
        <h2>Third-party tools & AI</h2>
        <p>
          External platforms, model providers and marketplaces have their own
          terms, charges and availability. Their inclusion in a technology list
          does not imply a partnership or endorsement.
        </p>
        <p>
          AI outputs may be incomplete or incorrect. Users should check sources,
          test outputs and keep appropriate human review before consequential
          actions. Access to client data and third-party AI processing require
          agreement in the engagement scope.
        </p>
      </section>
      <section>
        <h2>Privacy</h2>
        <p>
          The <Link href="/privacy">Privacy Policy</Link> explains website
          enquiry handling. Website terms do not replace a client data
          processing agreement or any safeguards needed for a specific
          processing activity.
        </p>
      </section>
      <section>
        <h2>Availability & liability</h2>
        <p>
          We take reasonable care with website information, but do not guarantee
          uninterrupted availability or that every description will suit your
          particular requirements. Liability for a paid engagement is governed
          by the applicable agreement and law. Nothing here excludes liability
          or rights that cannot lawfully be excluded.
        </p>
      </section>
      <section>
        <h2>Governing law, disputes & changes</h2>
        <p>
          These website terms are governed by the laws of Rwanda, subject to any
          mandatory protections that apply. Contact us first to seek resolution
          of a website dispute. If unresolved, disputes may be brought before
          the competent courts of Rwanda, unless applicable law requires another
          forum. A client agreement may specify its own dispute process.
        </p>
        <p>
          We may update these website terms. The effective date above identifies
          this version; an update does not automatically change an existing
          signed contract.
        </p>
      </section>
    </PolicyPage>
  )
}
