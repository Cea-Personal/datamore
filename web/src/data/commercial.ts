export const servicePackages = [
  {
    id: 'discovery',
    title: 'Discovery Call',
    description:
      'A 30-minute conversation about your business, systems and next step.',
    deliverables: ['Problem and goals review', 'Recommended next step'],
    price: 'Free',
    solution: 'all',
  },
  {
    id: 'data-automation-audit',
    title: 'Data & Automation Audit',
    description:
      'Find the bottlenecks before investing in a platform or a new workflow.',
    deliverables: [
      'Current-state system and workflow map',
      'Prioritized opportunities and risks',
      'Implementation roadmap and scope',
    ],
    price: 'Scoped quotation',
    solution: 'all',
  },
  {
    id: 'workflow-automation',
    title: 'Workflow Automation',
    description:
      'Turn one repetitive business process into a dependable workflow.',
    deliverables: [
      'One agreed workflow and integrations',
      'Validation, retries and approval steps',
      'Handover documentation',
    ],
    price: 'Scoped quotation',
    solution: 'ai-automation',
  },
  {
    id: 'api-data-integration',
    title: 'API & Data Integration',
    description:
      'Move information between the business systems your team already uses.',
    deliverables: [
      'Agreed source and destination connection',
      'Field mapping and validation',
      'Failure handling and runbook',
    ],
    price: 'Scoped quotation',
    solution: 'system-integration',
  },
  {
    id: 'bi-starter',
    title: 'Business Intelligence Starter',
    description:
      'Create a shared view of the numbers that matter to your business.',
    deliverables: [
      'Agreed source data and metric definitions',
      'One focused dashboard',
      'Refresh schedule and user handover',
    ],
    price: 'Scoped quotation',
    solution: 'data-analytics',
  },
  {
    id: 'ai-knowledge-assistant',
    title: 'AI Knowledge Assistant',
    description: 'Make approved company documents easier to search and use.',
    deliverables: [
      'Document ingestion and retrieval',
      'Answers with supporting sources',
      'Evaluation set and human escalation',
    ],
    price: 'Scoped quotation',
    solution: 'ai-automation',
  },
  {
    id: 'data-platform',
    title: 'Data Platform Implementation',
    description:
      'Build the foundation for reliable reporting and future automation.',
    deliverables: [
      'Pipelines, warehouse and data models',
      'Quality checks and deployment configuration',
      'Architecture documentation and handover',
    ],
    price: 'Scoped quotation',
    solution: 'data-analytics',
  },
  {
    id: 'managed-data-automation',
    title: 'Managed Data & Automation',
    description:
      'Ongoing maintenance for an agreed set of pipelines, dashboards or workflows.',
    deliverables: [
      'Monitoring and incident triage',
      'Maintenance and agreed improvements',
      'Regular service review',
    ],
    price: 'Monthly plan, quoted to scope',
    solution: 'managed-services',
  },
] as const

// Catalogue entries describe the product direction. No marketplace listing is verified yet.
export const products = [
  {
    slug: 'automation-templates',
    title: 'Automation Templates',
    icon: 'account_tree',
    description:
      'Reusable workflows for reporting, document processing and everyday operations.',
    problem:
      'Teams repeatedly build the same connections and routing logic from scratch.',
    technologies: ['n8n', 'REST APIs', 'Webhooks'],
    includes: [
      'Workflow configuration',
      'Connection and credential guide',
      'Sample inputs and error-handling notes',
    ],
    setup: [
      'Review the supported app versions and required accounts.',
      'Import the workflow into your own n8n environment.',
      'Add your credentials and test with sample data before enabling it.',
    ],
    service: 'workflow-automation',
  },
  {
    slug: 'ai-agents-skills',
    title: 'AI Agents & Skills',
    icon: 'smart_toy',
    description:
      'Focused agent packages, reusable skills and orchestration patterns for knowledge work.',
    problem:
      'An assistant needs clear tools, boundaries and evaluation before it can help with a business task.',
    technologies: ['LLM APIs', 'Python', 'Agent orchestration'],
    includes: [
      'Task instructions and tool configuration',
      'Example inputs and evaluation guidance',
      'Human review and access-control notes',
    ],
    setup: [
      'Check the required model provider and runtime.',
      'Configure approved tools and knowledge sources.',
      'Evaluate representative tasks and review permissions before use.',
    ],
    service: 'ai-knowledge-assistant',
  },
  {
    slug: 'data-engineering-kits',
    title: 'Data Engineering Kits',
    icon: 'database',
    description:
      'Pipeline templates, connectors and data quality components for repeatable delivery.',
    problem:
      'Reliable ingestion and validation should not need a fresh implementation for every data source.',
    technologies: ['Python', 'SQL', 'dbt', 'PostgreSQL'],
    includes: [
      'Pipeline and transformation templates',
      'Configuration and sample data',
      'Validation checks and operational guidance',
    ],
    setup: [
      'Review source and warehouse compatibility.',
      'Configure connections and environment settings.',
      'Run validation against a test dataset before scheduling production jobs.',
    ],
    service: 'data-platform',
  },
  {
    slug: 'solution-accelerators',
    title: 'Solution Accelerators',
    icon: 'deployed_code',
    description:
      'Starting architectures for analytics platforms, knowledge assistants and connected workflows.',
    problem:
      'A well-defined starting point can reduce repetitive setup while leaving room for your requirements.',
    technologies: ['Docker', 'PostgreSQL', 'LLM APIs', 'n8n'],
    includes: [
      'Reference architecture and configuration',
      'Deployment and customization guide',
      'Testing and handover checklist',
    ],
    setup: [
      'Check deployment requirements and the scope of the package.',
      'Adapt configuration and access policies to your environment.',
      'Test integrations, security boundaries and recovery before launch.',
    ],
    service: 'data-automation-audit',
  },
] as const

export const technologyGroups = [
  {
    title: 'Data foundations',
    tools: [
      'Python',
      'SQL',
      'dbt',
      'Airbyte',
      'Apache Airflow',
      'PostgreSQL',
      'Snowflake',
      'Databricks',
    ],
  },
  {
    title: 'Analytics',
    tools: ['Power BI', 'Metabase', 'Looker Studio', 'BigQuery'],
  },
  {
    title: 'AI & automation',
    tools: [
      'n8n',
      'OpenAI',
      'Anthropic Claude',
      'LangChain',
      'LlamaIndex',
      'Qdrant',
    ],
  },
  {
    title: 'Integration & delivery',
    tools: [
      'REST APIs',
      'GraphQL',
      'Docker',
      'Terraform',
      'AWS',
      'Azure',
      'GitHub Actions',
    ],
  },
] as const

export function assessmentLink(service: string) {
  return `/contact?service=${encodeURIComponent(service)}`
}
