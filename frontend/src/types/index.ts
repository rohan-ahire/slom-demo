// User types
export type UserRole = 'viewer' | 'analyst' | 'steward' | 'admin';

export interface User {
  id: string;
  email: string;
  name: string;
  role: UserRole;
  domain?: string;
  is_active: boolean;
}

// Metric types
export type MetricStatus = 'draft' | 'certified' | 'deprecated';

export interface Metric {
  id: string;
  name: string;
  domain: string;
  status: MetricStatus;
  description?: string;
  definition_text?: string;
  logic_text?: string;
  owner: string;
  owner_name: string;
  steward?: string;
  steward_name?: string;
  version: number;
  created_at: string;
  updated_at: string;
}

export interface MetricVersion {
  id: string;
  metric_id: string;
  version: number;
  created_at: string;
  created_by: string;
  created_by_name: string;
  change_summary: string;
  logic_text: string;
  definition_text?: string;
}

// Approval types
export type ApprovalStatus = 'pending' | 'approved' | 'changes_requested' | 'rejected';

export interface ApprovalComment {
  id: string;
  approval_id: string;
  author_id: string;
  author_name: string;
  content: string;
  created_at: string;
}

export interface ApprovalRequest {
  id: string;
  metric_id: string;
  metric_name: string;
  from_version: number;
  to_version: number;
  status: ApprovalStatus;
  requested_by: string;
  requested_by_name: string;
  requested_at: string;
  reviewed_by?: string;
  reviewed_by_name?: string;
  reviewed_at?: string;
  comments: ApprovalComment[];
  old_logic?: string;
  new_logic?: string;
}

// Activity types
export type ActivityAction =
  | 'metric_created'
  | 'metric_updated'
  | 'metric_certified'
  | 'metric_deprecated'
  | 'version_created'
  | 'approval_requested'
  | 'approval_approved'
  | 'approval_rejected'
  | 'approval_changes_requested'
  | 'user_created'
  | 'user_updated'
  | 'user_role_changed';

export interface ActivityLog {
  id: string;
  ts: string;
  actor_id: string;
  actor_name: string;
  action: ActivityAction;
  entity_type: string;
  entity_id: string;
  entity_name?: string;
  summary: string;
  metadata?: Record<string, unknown>;
}

// Usage types
export interface UsageDaily {
  metric_id: string;
  date: string;
  count: number;
  unique_users?: number;
}

// Impact types
export interface ImpactDashboard {
  id: string;
  name: string;
  url?: string;
  owner?: string;
}

export interface ImpactPipeline {
  id: string;
  name: string;
  job_id?: string;
  schedule?: string;
}

export interface Impact {
  metric_id: string;
  dashboards: ImpactDashboard[];
  pipelines: ImpactPipeline[];
  queries_count: number;
  downstream_metrics: string[];
  last_analyzed?: string;
}

// Domain types
export interface Domain {
  id: string;
  name: string;
  description?: string;
  metric_count: number;
}

// Admin stats
export interface AdminStats {
  total_users: number;
  active_users: number;
  total_metrics: number;
  metric_status_counts: Record<string, number>;
  total_approvals: number;
  pending_approvals: number;
  approval_status_counts: Record<string, number>;
  role_counts: Record<string, number>;
}
