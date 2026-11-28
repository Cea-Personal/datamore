import type { DashboardData } from './types'

export const sampleDashboard: DashboardData = {
  organization: 'NovaCore Systems', user_name: 'Michael', system_status: 'Operational',
  metrics: [
    { label: 'Active pipelines', value: '24', detail: '3 running now', tone: 'cyan' },
    { label: 'Data processed', value: '1.8 TB', detail: '+12.4% this week', tone: 'violet' },
    { label: 'System health', value: '99.98%', detail: 'All systems nominal', tone: 'green' },
    { label: 'AI tasks', value: '148', detail: '32h saved this month', tone: 'rose' },
  ],
  activities: [
    { id: 1, title: 'Customer 360 pipeline completed', agent: 'Pipeline agent', created_at: '2 minutes ago', environment: 'Production', status: 'success' },
    { id: 2, title: 'dbt Core deployed to Analytics', agent: 'Deployment agent', created_at: '18 minutes ago', environment: 'Staging', status: 'success' },
    { id: 3, title: 'Schema changes synced to repository', agent: 'Repository agent', created_at: '42 minutes ago', environment: 'Main', status: 'running' },
    { id: 4, title: 'Freshness threshold approaching', agent: 'Quality agent', created_at: '1 hour ago', environment: 'Review', status: 'review' },
  ],
  workspaces: [
    { id: 'ws_neural', name: 'Neural-Sync-X', region: 'US-EAST-1', status: 'syncing', utilization: 92 },
    { id: 'ws_ledger', name: 'Quantum-Ledger-V4', region: 'EU-WEST-1', status: 'active', utilization: 45 },
    { id: 'ws_customer', name: 'Customer Intelligence', region: 'US-WEST-2', status: 'review', utilization: 68 },
  ],
}
