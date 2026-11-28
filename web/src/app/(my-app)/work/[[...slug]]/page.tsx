import { notFound, permanentRedirect } from 'next/navigation'
import { solutionUseCases, solutionUseCaseHref } from '@data/v1'

export default async function WorkPage({
  params,
}: {
  params: Promise<{ slug?: string[] }>
}) {
  const { slug } = await params
  if (!slug?.length) permanentRedirect('/solutions')
  if (slug.length !== 1) notFound()
  const useCase = solutionUseCases.find((item) => item.slug === slug[0])
  if (!useCase) notFound()
  permanentRedirect(solutionUseCaseHref(useCase))
}
