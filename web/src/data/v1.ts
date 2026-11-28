export const assessmentLabel = 'Request a free assessment'
export const assessmentCTA = {
  title: 'Talk through your project',
  subtitle:
    'Start with a free 30-minute conversation. We will review your requirements before quoting any paid work.',
}

export const solutions = [
  {
    slug: 'data-analytics',
    title: 'Data & Analytics',
    icon: 'insights',
    description:
      'Bring sales, inventory and operational data into reports your team can trust.',
    deliverables: [
      'Connections to the business data you need',
      'A warehouse and shared metric definitions',
      'Dashboards with scheduled refreshes and data quality checks',
      'Documentation and a handover for your team',
    ],
    technical: [
      {
        id: 'data-foundations',
        title: 'Data foundations',
        description:
          'Pipelines move data from agreed sources into a warehouse. Validation checks, access permissions and visible failures are part of the implementation.',
      },
      {
        id: 'bi-analytics',
        title: 'Analytics & BI',
        description:
          'Shared data models define metrics consistently across dashboards. Reports include refresh schedules and checks against source records.',
      },
    ],
    tools: ['Python', 'SQL', 'PostgreSQL', 'dbt', 'Power BI'],
  },
  {
    slug: 'ai-automation',
    title: 'AI Automation',
    icon: 'smart_toy',
    description:
      'Search company knowledge and process documents with AI workflows that keep people in control.',
    deliverables: [
      'Connections to approved documents and business tools',
      'A knowledge assistant or document-processing workflow',
      'Validation, source references and human approval where needed',
      'Evaluation checks and operating instructions',
    ],
    technical: [
      {
        id: 'ai-workflows',
        title: 'Knowledge and document workflows',
        description:
          'Retrieval uses approved sources and respects document access. We test with representative questions or records, flag uncertainty and define when the workflow needs a person.',
      },
    ],
    tools: ['n8n', 'Python', 'LLM APIs', 'Qdrant', 'PostgreSQL'],
  },
  {
    slug: 'system-integration',
    title: 'System Integration',
    icon: 'hub',
    description:
      'Keep customer, order and financial information in sync across your business applications.',
    deliverables: [
      'Connections between agreed source and destination systems',
      'Field mapping, validation and duplicate checks',
      'Safe retries and alerts when an update fails',
      'A recovery runbook and connection documentation',
    ],
    technical: [
      {
        id: 'systems-integration',
        title: 'APIs, webhooks and scheduled syncs',
        description:
          'We confirm API access and platform compatibility before implementation. Authentication, data ownership, rate limits and recovery behaviour are defined for each connection.',
      },
    ],
    tools: ['REST APIs', 'GraphQL', 'n8n', 'Python', 'PostgreSQL'],
  },
  {
    slug: 'managed-services',
    title: 'Managed Support',
    icon: 'monitoring',
    description:
      'Maintain the pipelines, dashboards and workflows your business already depends on.',
    deliverables: [
      'An agreed monitoring and maintenance plan',
      'Investigation of failures within the support scope',
      'Connection updates and current operating documentation',
      'Regular reviews of recurring issues and improvements',
    ],
    technical: [
      {
        id: 'managed-support',
        title: 'Coverage and operating responsibilities',
        description:
          'We agree on the systems covered, access boundaries, response expectations and escalation path. Monitoring and maintenance use the tools appropriate to your existing environment.',
      },
    ],
    tools: [],
  },
] as const

export type SolutionSlug = (typeof solutions)[number]['slug']
export type SolutionUseCase = {
  slug: string
  title: string
  solutionSlug: SolutionSlug
  problem: string
  approach: readonly string[]
  evaluation: string
  aliases?: readonly string[]
  interactive?: boolean
}

export const solutionUseCases: readonly SolutionUseCase[] = [
  {
    slug: 'business-reporting',
    title: 'Sales reporting with shared business metrics',
    solutionSlug: 'data-analytics',
    problem:
      'Sales, finance and operations use separate spreadsheets and systems. Preparing a report takes hours, and the numbers do not always agree.',
    approach: [
      'Connect the relevant sources and validate incoming records.',
      'Agree on sales and inventory definitions in a shared data model.',
      'Deliver scheduled dashboards and compare them with source records.',
    ],
    evaluation:
      'Compare reporting preparation time, metric consistency and reconciliation errors with the current process.',
    aliases: ['scaling-data-maturity-for-growth'],
  },
  {
    slug: 'supply-chain-predictive-modeling',
    title: 'A clearer view of inventory and operations',
    solutionSlug: 'data-analytics',
    problem:
      'Teams cannot easily compare demand, stock levels and delivery performance across systems.',
    approach: [
      'Unify inventory, order and delivery information.',
      'Build shared operational metrics and exception views.',
      'Evaluate forecasting only after establishing data quality and a useful baseline.',
    ],
    evaluation:
      'Track stock availability, forecast error and the time needed to identify exceptions.',
  },
  {
    slug: 'data-driven-philanthropy-impact',
    title: 'Consistent reporting for an impact organization',
    solutionSlug: 'data-analytics',
    problem:
      'Programme teams use different spreadsheets and definitions, making it difficult to report outcomes consistently.',
    approach: [
      'Agree on programme measures and reporting definitions.',
      'Connect source data and document quality gaps.',
      'Build a shared view of activity and outcomes with appropriate access.',
    ],
    evaluation:
      'Review completeness, consistency and reporting effort with programme teams.',
  },
  {
    slug: 'enterprise-knowledge-retrieval',
    title: 'Find answers in approved company knowledge',
    solutionSlug: 'ai-automation',
    problem:
      'Employees spend time searching through company documents and asking colleagues the same questions.',
    approach: [
      'Select approved knowledge sources and respect access permissions.',
      'Retrieve relevant passages and return source-backed answers.',
      'Test against real questions and route uncertain answers to a person.',
    ],
    evaluation:
      'Measure answer usefulness, source accuracy and search time on an agreed set of questions.',
    interactive: true,
  },
  {
    slug: 'document-workflow-automation',
    title: 'Move documents from inbox to approved action',
    solutionSlug: 'ai-automation',
    problem:
      'People repeatedly read incoming documents, copy the same fields and forward them to the next person.',
    approach: [
      'Extract and classify the information needed for the process.',
      'Validate required fields and route uncertain records to a person.',
      'Send approved records to the destination system and make failures visible.',
    ],
    evaluation:
      'Compare handling time, extraction accuracy and the number of records needing manual correction against the current process.',
    interactive: true,
  },
  {
    slug: 'connected-customer-order-records',
    title: 'Keep customer and order records in sync',
    solutionSlug: 'system-integration',
    problem:
      'Sales, finance and operations maintain separate copies of customer and order information, creating duplicate entry and inconsistent records.',
    approach: [
      'Agree on the system of record and map the fields each team needs.',
      'Connect the applications through authenticated APIs or webhooks with validation and duplicate checks.',
      'Add safe retries, visible failure alerts and a documented recovery process.',
    ],
    evaluation:
      'Track synchronization delays, duplicate records, failed updates and time spent re-entering data.',
  },
  {
    slug: 'maintaining-business-critical-workflows',
    title: 'Keep reporting and workflows running as systems change',
    solutionSlug: 'managed-services',
    problem:
      'A live pipeline or workflow needs ongoing attention when credentials expire, source systems change or scheduled runs fail.',
    approach: [
      'Agree on the systems covered, access boundaries and support responsibilities.',
      'Monitor scheduled runs, investigate failures and maintain the agreed connections and documentation.',
      'Review recurring issues and prioritize improvements with the business.',
    ],
    evaluation:
      'Review failed runs, time to detect and resolve issues, recurring incidents and completion of agreed maintenance tasks.',
  },
]

export function findSolutionUseCase(slug: string) {
  return solutionUseCases.find(
    (item) => item.slug === slug || item.aliases?.includes(slug),
  )
}
export function solutionUseCaseHref(useCase: SolutionUseCase) {
  return `/solutions/${useCase.solutionSlug}#use-case-${useCase.slug}`
}
