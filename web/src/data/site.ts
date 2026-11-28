import type { Metadata } from 'next'
export const siteUrl = 'https://datamore.org'
export const siteDescription =
  'Datamore helps growing businesses connect their data, automate workflows and build reliable analytics and AI solutions. Discover our services and reusable automation products.'
export function withSocialMetadata(metadata: Metadata): Metadata {
  const title = typeof metadata.title === 'string' ? metadata.title : 'Datamore'
  const description = metadata.description || siteDescription
  const canonical = metadata.alternates?.canonical
  const url =
    typeof canonical === 'string' || canonical instanceof URL
      ? canonical
      : canonical?.url || '/'
  return {
    ...metadata,
    openGraph: {
      title,
      description,
      siteName: 'Datamore',
      type: 'website',
      url,
      images: [
        {
          url: '/hero_image.png',
          width: 2309,
          height: 1299,
          alt: 'Datamore data and automation illustration',
        },
      ],
    },
    twitter: {
      card: 'summary_large_image',
      title,
      description,
      images: ['/hero_image.png'],
    },
  }
}
