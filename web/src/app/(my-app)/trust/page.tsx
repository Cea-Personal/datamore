import { withSocialMetadata } from '@data/site'
import type { Metadata } from 'next'
import Link from 'next/link'
import PageHero from '../components/PageHero'
export const metadata: Metadata = withSocialMetadata({
  title: 'Security & Trust | Datamore',
  description:
    'Website data handling, responsible AI, project security scoping and privacy contacts at Datamore.',
  alternates: { canonical: '/trust' },
})
const topics = [
  {
    title: 'Website enquiries',
    text: 'The assessment form sends details through EmailJS to our business email service when online sending is enabled. It does not store submissions in the website CMS. An email alternative is available. Share a brief description first; arrange access to datasets separately.',
  },
  {
    title: 'Data location & access',
    text: 'EmailJS identifies the United States as its service location. For client work, agree on hosting regions, authorized users, subprocessors and transfer requirements before sharing data. Do not assume every tool in our technology catalogue is used to process your information.',
  },
  {
    title: 'Security in the project scope',
    text: 'Encryption requirements, credential management, access permissions, data separation, logging and recovery need to fit the system being built. We define the relevant controls, ownership and acceptance checks in the engagement rather than promise a universal infrastructure setup.',
  },
  {
    title: 'Responsible AI',
    text: 'Start with approved knowledge, respect source permissions and evaluate answers against representative questions. Keep source references, uncertainty handling and human approval in scope for workflows that can affect people or business operations.',
  },
  {
    title: 'Retention & deletion',
    text: 'Client engagements must specify retention, handover and deletion responsibilities. For website enquiry records, contact us to request access, correction or deletion. Provider retention and backup settings are separate from the public form’s behaviour.',
  },
  {
    title: 'Registration & procurement',
    text: 'This website makes no claim of an issued data controller or processor certificate, independent security certification or third-party audit. Request current legal entity details and available registration documentation during procurement.',
  },
]
export default function TrustPage() {
  return (
    <>
      <PageHero
        data={{
          title:
            'Clear boundaries.<br><span class="text-secondary">Responsible engineering.</span>',
          subtitle:
            'Understand what this website does with your information and what we agree before a project handles client data.',
          badge: { label: 'Security & Trust' },
          image: { alt: '', url: '' },
        }}
      />
      <section className="page-container pb-20">
        <div className="grid md:grid-cols-2 gap-gutter">
          {topics.map((t) => (
            <article key={t.title} className="content-card">
              <h2 className="text-headline-md mb-4">{t.title}</h2>
              <p className="text-body-lg text-on-surface-variant">{t.text}</p>
            </article>
          ))}
        </div>
        <div className="bg-primary-container text-white rounded-xl p-8 md:p-12 mt-10">
          <h2 className="text-headline-lg mb-4">
            Report a concern or ask a privacy question
          </h2>
          <p className="text-body-lg text-white/80 max-w-2xl mb-5">
            Email a brief description and affected page or service. Use
            “Security report” or “Privacy request” in the subject. Avoid sending
            credentials, sensitive records or exploit data in the first message;
            ask for a suitable exchange method.
          </p>
          <a
            href="mailto:contact@datamore.org?subject=Security%20or%20privacy%20enquiry"
            className="text-body-lg text-white underline underline-offset-4 break-all"
          >
            contact@datamore.org
          </a>
          <div className="flex flex-wrap gap-6 mt-8 text-label-md">
            <Link href="/privacy" className="underline underline-offset-4">
              Privacy Policy
            </Link>
            <Link href="/terms" className="underline underline-offset-4">
              Terms of Use
            </Link>
          </div>
        </div>
      </section>
    </>
  )
}
