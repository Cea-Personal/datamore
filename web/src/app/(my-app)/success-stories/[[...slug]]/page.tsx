import { notFound, permanentRedirect } from 'next/navigation'
import { solutionUseCases, solutionUseCaseHref } from '@data/v1'
const legacyAliases: Record<string, string> = {
  'case-study': 'business-reporting',
  'optimizing-liquidity-risk-for-tier-1-fintech': 'business-reporting',
  'fixing-broken-reporting-for-ecommerce-company': 'business-reporting',
  'scaling-data-operations-for-a-multi-channel-retailer': 'business-reporting',
}
export default async function SuccessStoriesPage({
  params,
}: {
  params: Promise<{ slug?: string[] }>
}) {
  const { slug } = await params
  if (!slug?.length) permanentRedirect('/solutions')
  if (slug.length !== 1) notFound()
  const canonical = Object.hasOwn(legacyAliases, slug[0])
    ? legacyAliases[slug[0]]
    : slug[0]
  const useCase = solutionUseCases.find((item) => item.slug === canonical)
  if (!useCase) notFound()
  permanentRedirect(solutionUseCaseHref(useCase))
}
