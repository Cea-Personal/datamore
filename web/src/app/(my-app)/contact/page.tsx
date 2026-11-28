import { withSocialMetadata } from '@data/site'
import type { Metadata } from 'next'
import ContactHero from '../components/ContactHero'
import { servicePackages } from '@data/commercial'
export const metadata: Metadata = withSocialMetadata({
  title: 'Free Data & AI Assessment | Datamore',
  description:
    'Arrange a free 30-minute discovery call or request a scoped data, integration or automation engagement.',
  alternates: { canonical: '/contact' },
})
export default async function ContactPage({
  searchParams,
}: {
  searchParams: Promise<{ service?: string | string[] }>
}) {
  const { service } = await searchParams
  const initialService =
    typeof service === 'string' &&
    (service === 'Product enquiry' ||
      servicePackages.some((p) => p.title === service))
      ? service
      : ''
  return <ContactHero initialService={initialService} key={initialService} />
}
