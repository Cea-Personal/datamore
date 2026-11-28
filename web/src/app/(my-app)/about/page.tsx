import { withSocialMetadata } from '@data/site'
import type { Metadata } from 'next'
import Link from 'next/link'
import CTA from '../components/CTA'
import PageHero from '../components/PageHero'
import { WhoWeHelp } from '../components/V1Sections'
import { assessmentCTA } from '@data/v1'

export const metadata: Metadata = withSocialMetadata({
  title: 'About Datamore | Data, AI & Automation',
  description:
    'A founder-led technology consultancy based in Kigali, Rwanda, helping growing businesses build reliable data systems and intelligent automation.',
  alternates: { canonical: '/about' },
})
export default function AboutPage() {
  return (
    <>
      <PageHero
        data={{
          title:
            'Useful technology.<br><span class="text-secondary">Built with care.</span>',
          subtitle:
            'Datamore is a founder-led technology consultancy based in Kigali, Rwanda. We help growing businesses connect their data, automate work and build systems they can rely on.',
          badge: { label: 'About Datamore' },
          image: { alt: '', url: '' },
        }}
      />
      <div className="reading-container pb-20 space-y-12">
        <section>
          <h2 className="text-headline-lg mb-4">Our mission</h2>
          <p className="text-body-lg text-on-surface-variant">
            To make reliable data infrastructure, intelligent automation and
            modern engineering capabilities accessible to growing businesses.
          </p>
        </section>
        <section>
          <h2 className="text-headline-lg mb-4">
            A business with an engineering focus
          </h2>
          <p className="text-body-lg text-on-surface-variant">
            Growing teams have capable people and useful information.
            Disconnected tools and repetitive processes get in their way.
            Datamore brings data engineering, analytics, integration and AI
            automation together to solve those everyday problems.
          </p>
          <p className="text-body-lg text-on-surface-variant mt-4">
            We work directly with you to define the problem, agree on a focused
            scope and document what we build. Remote collaboration supports
            organizations in Rwanda and internationally, with delivery
            arrangements agreed for each project.
          </p>
        </section>
        <section>
          <h2 className="text-headline-lg mb-4">How we build</h2>
          <ul className="list-disc pl-6 space-y-4 text-body-lg text-on-surface-variant">
            <li>Understand the business process before choosing technology.</li>
            <li>
              Start with a useful implementation and clear acceptance criteria.
            </li>
            <li>
              Make data quality, failure handling and documentation part of
              delivery.
            </li>
            <li>
              Keep access limited and human judgment in consequential AI
              decisions.
            </li>
            <li>
              Choose maintainable systems and make ownership clear at handover.
            </li>
          </ul>
        </section>
        <section>
          <h2 className="text-headline-lg mb-4">
            Services, products and lasting support
          </h2>
          <p className="text-body-lg text-on-surface-variant">
            Alongside project delivery, we are developing reusable workflow
            templates, AI skills and engineering accelerators. Managed support
            can keep agreed systems maintained as business needs change.
          </p>
          <div className="flex flex-wrap gap-6 mt-6 text-label-md text-secondary">
            <Link href="/services" className="hover:underline">
              Service packages
            </Link>
            <Link href="/products" className="hover:underline">
              Product catalogue
            </Link>
            <Link href="/trust" className="hover:underline">
              Security & Trust
            </Link>
          </div>
        </section>
        <section>
          <h2 className="text-headline-lg mb-4">Work with Datamore</h2>
          <p className="text-body-lg text-on-surface-variant">
            Based in Kigali, Rwanda. Contact us to discuss expertise relevant to
            your project, working arrangements and company documentation during
            procurement.
          </p>
          <a
            href="mailto:contact@datamore.org"
            className="inline-block mt-4 text-secondary text-body-lg underline underline-offset-4"
          >
            contact@datamore.org
          </a>
        </section>
      </div>
      <WhoWeHelp />
      <CTA data={assessmentCTA} />
    </>
  )
}
