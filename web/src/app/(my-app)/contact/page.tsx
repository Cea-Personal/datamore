import type { Metadata } from 'next'
import { withSocialMetadata } from '@data/site'
import { enquiryTopic } from '@data/commercial'
import ContactHero from '../components/ContactHero'

export const metadata: Metadata = withSocialMetadata({
  title: 'Request a Free Assessment | Datamore',
  description:
    'Tell us about your data or automation requirements and arrange a free 30-minute conversation.',
  alternates: { canonical: '/contact' },
})
export default async function ContactPage({
  searchParams,
}: {
  searchParams: Promise<{ service?: string | string[] }>
}) {
  const { service } = await searchParams
  const initialService = enquiryTopic(service)
  return <ContactHero initialService={initialService} key={initialService} />
}
