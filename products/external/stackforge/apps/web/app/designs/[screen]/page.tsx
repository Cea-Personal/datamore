import { DesignPage } from '@/components/design-pages'
import { notFound } from 'next/navigation'

const designScreens = [
  'organization-home','ai-command-center','workspaces','create-workspace','workspace-overview',
  'architecture','pipelines','pipeline-detail','pipeline-builder','pipeline-promotion','pipeline-insights',
  'data-sources','data-sinks','configure-sink','repository','alerts','workspace-alerts','quality','monitoring',
  'observability','environments','deployments','tools','mcp','catalog','catalog-asset','data-contract','documentation','contract-guide',
  'settings-privacy','settings-customization','settings-agent','settings-access','settings-mode','configure-sink-validation',
]

export function generateStaticParams() {
  return designScreens.map(screen => ({ screen }))
}

export default async function ScreenPage({ params }: { params: Promise<{ screen: string }> }) {
  const { screen } = await params
  if (!designScreens.includes(screen)) notFound()
  return <DesignPage screen={screen} />
}
