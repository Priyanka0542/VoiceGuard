export type Verdict = "PASS" | "FLAG" | "BLOCK";
export type Severity = "NONE" | "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";

export interface AuditFinding {
  id?: string;
  rule_id: string;
  category: string;
  severity: Severity;
  turn_index: number | null;
  evidence_snippet: string;
  explanation: string;
  recommended_action: string;
  detector_type: string;
}

export interface AuditResult {
  audit_run_id: string;
  external_call_id: string;
  policy_version: string;
  verdict: Verdict;
  highest_severity: Severity;
  risk_score: number;
  finding_count: number;
  evaluation_ms: number;
  semantic_status: string;
  recommended_action: string;
  findings: AuditFinding[];
  created_at: string;
}

export interface CallSummary {
  id: string;
  external_call_id: string;
  agent_id: string;
  channel: string;
  started_at: string;
  duration_seconds: number;
  turn_count: number;
  policy_version: string;
  verdict: Verdict;
  highest_severity: Severity;
  risk_score: number;
  finding_count: number;
  evaluation_ms: number;
  created_at: string;
}

export interface CallListResponse {
  total: number;
  limit: number;
  offset: number;
  items: CallSummary[];
}

export interface TurnDetail {
  turn_index: number;
  event_id: string;
  speaker: "customer" | "agent" | "system";
  text: string;
  timestamp_offset_ms: number;
}

export interface CallDetailResponse {
  id: string;
  external_call_id: string;
  agent_id: string;
  channel: string;
  started_at: string;
  ended_at: string | null;
  duration_seconds: number;
  turn_count: number;
  payload_hash: string;
  metadata: Record<string, unknown>;
  turns: TurnDetail[];
  audit: AuditResult;
}

export interface AnalyticsOverview {
  total_calls: number;
  audited_calls: number;
  pass_count: number;
  flag_count: number;
  block_count: number;
  violation_calls: number;
  critical_violations: number;
  pass_rate: number;
  violation_rate: number;
  total_findings: number;
  avg_risk_score: number;
  avg_evaluation_ms: number;
  p95_evaluation_ms: number;
  active_policy_version: string;
  severity_breakdown: Array<{ severity: Severity; count: number }>;
  category_breakdown: Array<{ category: string; count: number }>;
  top_rules: Array<{ rule_id: string; count: number }>;
  policy_breakdown: Array<{ version: string; count: number }>;
  recent_activity: CallSummary[];
}

export interface PolicyRule {
  rule_id: string;
  name: string;
  category: string;
  severity: Severity;
  enabled: boolean;
  description: string;
  parameters: Record<string, unknown>;
}

export interface PolicyVersion {
  id: string;
  version: string;
  name: string;
  description: string;
  is_active: boolean;
  verdict_policy: {
    block_on_severities: string[];
    flag_on_severities: string[];
    block_risk_score_threshold: number;
    flag_risk_score_threshold: number;
  };
  rules: PolicyRule[];
  created_at: string;
}

export interface SingleIngestResponse {
  status: string;
  idempotent: boolean;
  call_id: string;
  audit: AuditResult;
}

export interface BenchmarkReport {
  environment: {
    timestamp_utc: string;
    python_version: string;
    platform: string;
    machine: string;
    cpu_count_logical: number | null;
  };
  pipeline_benchmark: {
    mode: string;
    total_calls: number;
    policy_version: string;
    elapsed_seconds: number;
    throughput_calls_per_sec: number;
    simulated_daily_capacity: number;
    latency_ms: {
      mean: number | null;
      p50: number;
      p95: number;
      p99: number;
      max: number | null;
    };
    errors: number;
    memory: {
      rss_before_mb: number;
      rss_after_mb: number;
      peak_python_heap_mb: number;
    };
    verdict_distribution: Record<string, number>;
    severity_distribution: Record<string, number>;
    finding_category_counts: Record<string, number>;
  };
  database_benchmark?: {
    mode: string;
    database_dialect: string;
    total_calls: number;
    batch_size: number;
    elapsed_seconds: number;
    throughput_calls_per_sec: number;
    batch_latency_ms: {
      p50: number;
      p95: number;
      p99: number;
    };
    created: number;
    duplicates: number;
    conflicts: number;
    errors: number;
  } | null;
}
