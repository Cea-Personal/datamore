import { notFound, permanentRedirect } from 'next/navigation'
import { practicalInsights } from '@data/public-insights'

export default async function InsightsPage({
  params,
}: {
  params: Promise<{ slug?: string[] }>
}) {
  const { slug } = await params
  if (!slug?.length) permanentRedirect('/resources')
  if (slug.length !== 1 || !practicalInsights.some((i) => i.slug === slug[0]))
    notFound()
  permanentRedirect(`/resources/${slug[0]}`)
}
