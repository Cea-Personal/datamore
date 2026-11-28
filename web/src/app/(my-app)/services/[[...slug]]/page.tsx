import { notFound, permanentRedirect } from 'next/navigation'

const destinations: Record<string, string> = {
  'data-foundations': '/solutions/data-analytics#data-foundations',
  'data-foundation': '/solutions/data-analytics#data-foundations',
  'bi-analytics': '/solutions/data-analytics#bi-analytics',
  'systems-integration': '/solutions/system-integration#systems-integration',
  'system-integration': '/solutions/system-integration#systems-integration',
  'ai-automation': '/solutions/ai-automation#ai-workflows',
}
export default async function ServicePage({
  params,
}: {
  params: Promise<{ slug?: string[] }>
}) {
  const { slug } = await params
  if (!slug?.length) permanentRedirect('/solutions')
  if (slug.length !== 1 || !Object.hasOwn(destinations, slug[0])) notFound()
  permanentRedirect(destinations[slug[0]])
}
