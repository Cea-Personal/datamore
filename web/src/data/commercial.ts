import { solutions } from './v1'

export const products = [
  {
    slug: 'automation-templates',
    title: 'Automation Templates',
    icon: 'account_tree',
    description:
      'n8n workflows for reporting, document processing and everyday operations.',
  },
  {
    slug: 'ai-agents-skills',
    title: 'AI Agents & Skills',
    icon: 'smart_toy',
    description:
      'Reusable agent instructions, skills and tool configurations for specific business tasks.',
  },
  {
    slug: 'engineering-kits',
    title: 'Engineering Kits',
    icon: 'database',
    description:
      'Pipeline templates, connectors and starting architectures for data and AI systems.',
  },
] as const

export const productAliases: Record<string, string> = {
  'data-engineering-kits': 'engineering-kits',
  'solution-accelerators': 'engineering-kits',
}

// Preserve enquiry context from older package links after removing the catalogue.
const legacyTopics: Record<string, string> = {
  'Discovery Call': '',
  'Data & Automation Audit': '',
  'Workflow Automation': 'AI Automation',
  'AI Knowledge Assistant': 'AI Automation',
  'API & Data Integration': 'System Integration',
  'Business Intelligence Starter': 'Data & Analytics',
  'Data Platform Implementation': 'Data & Analytics',
  'Managed Data & Automation': 'Managed Support',
}
export function enquiryTopic(value?: string | string[]) {
  if (typeof value !== 'string') return ''
  if (value === 'Product enquiry' || solutions.some((s) => s.title === value))
    return value
  return Object.hasOwn(legacyTopics, value) ? legacyTopics[value] : ''
}
export function assessmentLink(topic: string) {
  return `/contact?service=${encodeURIComponent(topic)}`
}
