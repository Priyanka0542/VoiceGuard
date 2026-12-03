import type {
  AnalyticsOverview,
  BenchmarkReport,
  CallDetailResponse,
  CallListResponse,
  PolicyVersion,
  SingleIngestResponse,
} from "./types";

const API_BASE = "";

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
    ...init,
  });
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const errBody = await res.json();
      if (typeof errBody?.detail === "string") {
        message = errBody.detail;
      } else if (Array.isArray(errBody?.detail)) {
        message = errBody.detail.map((d: { msg?: string }) => d.msg).filter(Boolean).join("; ");
      }
    } catch {
      // ignore non-json error body
    }
    throw new Error(message);
  }
  return (await res.json()) as T;
}

export function fetchAnalyticsOverview(policyVersion?: string): Promise<AnalyticsOverview> {
  const qs = policyVersion ? `?policy_version=${encodeURIComponent(policyVersion)}` : "";
  return requestJson(`/api/v1/analytics/overview${qs}`);
}

export function fetchCalls(params: {
  limit?: number;
  offset?: number;
  verdict?: string;
  severity?: string;
  category?: string;
  policy_version?: string;
  search?: string;
  date_from?: string;
  date_to?: string;
}): Promise<CallListResponse> {
  const sp = new URLSearchParams();
  if (params.limit !== undefined) sp.set("limit", String(params.limit));
  if (params.offset !== undefined) sp.set("offset", String(params.offset));
  if (params.verdict) sp.set("verdict", params.verdict);
  if (params.severity) sp.set("severity", params.severity);
  if (params.category) sp.set("category", params.category);
  if (params.policy_version) sp.set("policy_version", params.policy_version);
  if (params.search) sp.set("search", params.search);
  if (params.date_from) sp.set("date_from", params.date_from);
  if (params.date_to) sp.set("date_to", params.date_to);
  const qs = sp.toString();
  return requestJson(`/api/v1/calls${qs ? `?${qs}` : ""}`);
}

export function fetchCallDetail(
  externalCallId: string,
  policyVersion?: string
): Promise<CallDetailResponse> {
  const qs = policyVersion ? `?policy_version=${encodeURIComponent(policyVersion)}` : "";
  return requestJson(`/api/v1/calls/${encodeURIComponent(externalCallId)}${qs}`);
}

export function fetchPolicies(): Promise<PolicyVersion[]> {
  return requestJson("/api/v1/policies");
}

export function activatePolicy(version: string): Promise<PolicyVersion> {
  return requestJson(`/api/v1/policies/${encodeURIComponent(version)}/activate`, {
    method: "POST",
  });
}

export function togglePolicyRule(
  version: string,
  ruleId: string,
  enabled: boolean
): Promise<PolicyVersion> {
  return requestJson(
    `/api/v1/policies/${encodeURIComponent(version)}/rules/${encodeURIComponent(ruleId)}`,
    {
      method: "PATCH",
      body: JSON.stringify({ enabled }),
    }
  );
}

export function ingestCall(payload: {
  external_call_id: string;
  agent_id: string;
  policy_version?: string;
  turns: Array<{ speaker: string; text: string; timestamp_offset_ms?: number }>;
}): Promise<SingleIngestResponse> {
  return requestJson("/api/v1/calls/ingest", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchBenchmarks(): Promise<BenchmarkReport[]> {
  return requestJson("/api/v1/benchmarks");
}

export function runLiveBenchmark(totalCalls: number): Promise<BenchmarkReport> {
  return requestJson("/api/v1/benchmarks/run", {
    method: "POST",
    body: JSON.stringify({ total_calls: totalCalls }),
  });
}
