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

export interface PipelineRunMetrics {
  mode: string;
  workers: number;
  chunk_size: number | null;
  max_in_flight_chunks: number | null;
  total_calls: number;
  successful_audits: number;
  failed_audits: number;
  elapsed_seconds: number;
  throughput_calls_per_sec: number;
  simulated_daily_capacity: number;
  latency_ms: {
    mean_ms: number;
    p50_ms: number;
    p95_ms: number;
    p99_ms: number;
    max_ms: number;
  };
  memory: {
    rss_before_mb: number;
    rss_after_mb: number;
    rss_delta_mb: number;
    peak_python_heap_mb: number;
  };
  verdict_distribution: Record<string, number>;
  severity_distribution: Record<string, number>;
  finding_category_counts: Record<string, number>;
}

export interface BenchmarkReport {
  environment: {
    timestamp_utc: string;
    os: string;
    python_version: string;
    cpu_model: string;
    cpu_count_physical: number | null;
    cpu_count_logical: number | null;
    total_ram_gb: number;
    database_config: string;
  };
  workload_assumptions: {
    total_calls: number;
    seed: number;
    policy_version: string;
    semantic_evaluator: string;
    transcript_turn_range: string;
    scenario_mix: Record<string, string>;
  };
  sequential: PipelineRunMetrics;
  concurrent: PipelineRunMetrics;
  comparison: {
    speedup_factor: number;
    throughput_gain_pct: number;
    sequential_p95_ms: number;
    concurrent_p95_ms: number;
    observed_bottlenecks: string[];
  };
  database_benchmark?: {
    mode: string;
    database_dialect: string;
    total_calls: number;
    batch_size: number;
    elapsed_seconds: number;
    throughput_calls_per_sec: number;
    batch_p50_ms: number;
    batch_p95_ms: number;
    batch_p99_ms: number;
    created: number;
    duplicates: number;
    conflicts: number;
    errors: number;
  } | null;
}
