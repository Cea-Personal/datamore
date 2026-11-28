import type { Metadata } from 'next'
import Link from 'next/link'
import { withSocialMetadata } from '@data/site'
import PageHero from '../components/PageHero'

export const metadata: Metadata = withSocialMetadata({
  title: 'About Datamore | Kigali, Rwanda',
  description:
    'A founder-led data and automation consultancy based in Kigali, working with growing organizations in Rwanda and internationally.',
  alternates: { canonical: '/about' },
})
export default function AboutPage() {
  return (
    <>
      <PageHero
        data={{
          title: 'About Datamore',
          subtitle:
            'A founder-led data and automation consultancy based in Kigali, Rwanda.',
          image: { alt: '', url: '' },
        }}
      />
      <article className="reading-container pb-20 space-y-10">
        <section>
          <h2 className="text-headline-lg mb-4">Our mission</h2>
          <p className="text-body-lg text-on-surface-variant">
            To make reliable data infrastructure and intelligent automation
            accessible to growing businesses.
          </p>
        </section>
        <section>
          <h2 className="text-headline-lg mb-4">Who we work with</h2>
          <p className="text-body-lg text-on-surface-variant">
            Growing businesses, retailers and impact organizations that need
            better reporting, connected systems or fewer manual processes.
          </p>
        </section>
        <section>
          <h2 className="text-headline-lg mb-4">Working with Datamore</h2>
          <p className="text-body-lg text-on-surface-variant">
            You work directly with a founder-led consultancy. We collaborate
            remotely with teams in Rwanda and internationally, agreeing on
            working arrangements for each engagement.
          </p>
          <a
            href="mailto:contact@datamore.org"
            className="inline-block mt-5 text-secondary text-body-lg underline underline-offset-4"
          >
            contact@datamore.org
          </a>
          <p className="mt-5 text-body-md text-on-surface-variant">
            Read about data handling and project security on our{' '}
            <Link href="/trust" className="text-secondary underline">
              Security & Trust
            </Link>{' '}
            page.
          </p>
        </section>
      </article>
    </>
  )
}
