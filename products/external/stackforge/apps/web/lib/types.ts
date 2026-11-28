export type Mode = 'ai-native' | 'dual'

export interface Metric { label: string; value: string; detail: string; tone: string }
export interface Activity { id: number; title: string; agent: string; created_at: string; environment: string; status: string }
export interface Workspace { id: string; name: string; region: string; status: string; utilization: number }
export interface DashboardData { organization: string; user_name: string; system_status: string; metrics: Metric[]; activities: Activity[]; workspaces: Workspace[] }
export interface AgentResponse { task_id: string; status: 'planning' | 'requires_approval'; title: string; summary: string; steps: string[]; agent: string; created_at: string }
