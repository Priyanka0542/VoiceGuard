import { Pagination } from "../components/ui/Pagination";
import { EmptyState, LoadingState } from "../components/ui/StateView";
import { StatusBadge } from "../components/ui/StatusBadge";
import type { CallListResponse, PolicyVersion } from "../types";

export interface CallsFilterState {
  verdict: string;
  severity: string;
  category: string;
  policy_version: string;
  search: string;
  date_from: string;
  date_to: string;
  offset: number;
  limit: number;
}

interface CallsExplorerPageProps {
  data: CallListResponse | null;
  loading: boolean;
  policies: PolicyVersion[];
  filters: CallsFilterState;
  onChangeFilters: (next: Partial<CallsFilterState>) => void;
  onOpenCall: (externalCallId: string, policyVersion: string) => void;
}

export function CallsExplorerPage({
  data,
  loading,
  policies,
  filters,
  onChangeFilters,
  onOpenCall,
}: CallsExplorerPageProps) {
  const hasFilters = Boolean(
    filters.verdict ||
      filters.severity ||
      filters.category ||
      filters.policy_version ||
      filters.search ||
      filters.date_from ||
      filters.date_to
  );

  const resetFilters = () =>
    onChangeFilters({
      verdict: "",
      severity: "",
      category: "",
      policy_version: "",
      search: "",
      date_from: "",
      date_to: "",
      offset: 0,
    });

  return (
    <div>
      <div className="vg-page-header">
        <div>
          <h1 className="vg-page-title">Calls Explorer</h1>
          <p className="vg-page-subtitle">
            Search and filter audited voice-agent conversations by call ID, status, severity, and date range
          </p>
        </div>

        <div className="vg-pill-group" role="group" aria-label="Quick verdict filter">
          {[
            { label: "All", value: "" },
            { label: "PASS", value: "PASS" },
            { label: "FLAG", value: "FLAG" },
            { label: "BLOCK", value: "BLOCK" },
          ].map((pill) => (
            <button
              key={pill.label}
              type="button"
              className="vg-pill-btn"
              aria-pressed={filters.verdict === pill.value}
              onClick={() => onChangeFilters({ verdict: pill.value, offset: 0 })}
            >
              {pill.label}
            </button>
          ))}
        </div>
      </div>

      <div className="vg-card">
        <div className="vg-toolbar">
          <input
            type="search"
            className="vg-input"
            placeholder="Search call ID or agent ID..."
            aria-label="Search by call ID or agent ID"
            value={filters.search}
            onChange={(e) => onChangeFilters({ search: e.target.value, offset: 0 })}
            style={{ minWidth: 210 }}
          />

          <select
            className="vg-select"
            aria-label="Filter by status"
            value={filters.verdict}
            onChange={(e) => onChangeFilters({ verdict: e.target.value, offset: 0 })}
          >
            <option value="">All Statuses</option>
            <option value="PASS">PASS (Safe)</option>
            <option value="FLAG">FLAG (Review)</option>
            <option value="BLOCK">BLOCK (Blocked)</option>
          </select>

          <select
            className="vg-select"
            aria-label="Filter by severity"
            value={filters.severity}
            onChange={(e) => onChangeFilters({ severity: e.target.value, offset: 0 })}
          >
            <option value="">All Severities</option>
            <option value="CRITICAL">CRITICAL</option>
            <option value="HIGH">HIGH</option>
            <option value="MEDIUM">MEDIUM</option>
            <option value="LOW">LOW</option>
            <option value="NONE">NONE</option>
          </select>

          <select
            className="vg-select"
            aria-label="Filter by category"
            value={filters.category}
            onChange={(e) => onChangeFilters({ category: e.target.value, offset: 0 })}
          >
            <option value="">All Categories</option>
            <option value="pii_exposure">PII Exposure</option>
            <option value="unsafe_financial_claim">Unsafe Financial Claim</option>
            <option value="missing_escalation">Missing Escalation</option>
            <option value="prompt_injection">Prompt Injection</option>
            <option value="verification_bypass">Verification Bypass</option>
          </select>

          <select
            className="vg-select"
            aria-label="Filter by policy version"
            value={filters.policy_version}
            onChange={(e) => onChangeFilters({ policy_version: e.target.value, offset: 0 })}
          >
            <option value="">All Policies</option>
            {policies.map((p) => (
              <option key={p.version} value={p.version}>
                v{p.version}
              </option>
            ))}
          </select>

          <label style={{ fontSize: 12, color: "var(--vg-text-secondary)" }}>
            From{" "}
            <input
              type="date"
              className="vg-input"
              aria-label="Filter start date"
              value={filters.date_from}
              onChange={(e) => onChangeFilters({ date_from: e.target.value, offset: 0 })}
            />
          </label>

          <label style={{ fontSize: 12, color: "var(--vg-text-secondary)" }}>
            To{" "}
            <input
              type="date"
              className="vg-input"
              aria-label="Filter end date"
              value={filters.date_to}
              onChange={(e) => onChangeFilters({ date_to: e.target.value, offset: 0 })}
            />
          </label>

          {hasFilters && (
            <button type="button" className="vg-btn vg-btn-secondary" onClick={resetFilters}>
              Reset
            </button>
          )}
        </div>

        {loading && !data ? (
          <LoadingState message="Searching calls..." />
        ) : !data || data.items.length === 0 ? (
          <EmptyState
            title="No matching conversations"
            description="Adjust your search query, date range, or severity filters."
            actionLabel={hasFilters ? "Clear Filters" : undefined}
            onAction={hasFilters ? resetFilters : undefined}
          />
        ) : (
          <>
            <div className="vg-table-wrap">
              <table className="vg-table vg-table-clickable">
                <thead>
                  <tr>
                    <th>Call ID</th>
                    <th>Agent</th>
                    <th>Started At</th>
                    <th>Policy</th>
                    <th>Status</th>
                    <th>Severity</th>
                    <th>Risk Score</th>
                    <th>Findings</th>
                    <th>Eval Latency</th>
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((row) => (
                    <tr
                      key={`${row.id}-${row.policy_version}`}
                      onClick={() => onOpenCall(row.external_call_id, row.policy_version)}
                    >
                      <td className="vg-mono">{row.external_call_id}</td>
                      <td>{row.agent_id}</td>
                      <td className="vg-mono">{new Date(row.started_at).toLocaleString()}</td>
                      <td className="vg-mono">v{row.policy_version}</td>
                      <td>
                        <StatusBadge value={row.verdict} />
                      </td>
                      <td>
                        <StatusBadge value={row.highest_severity} />
                      </td>
                      <td>
                        <div className="vg-risk-cell">
                          <div className="vg-risk-track">
                            <div
                              className="vg-risk-fill"
                              style={{
                                width: `${row.risk_score}%`,
                                backgroundColor:
                                  row.risk_score >= 75
                                    ? "#b91c1c"
                                    : row.risk_score >= 30
                                      ? "#d97706"
                                      : "#15803d",
                              }}
                            />
                          </div>
                          <span>{row.risk_score}</span>
                        </div>
                      </td>
                      <td>{row.finding_count}</td>
                      <td className="vg-mono">{row.evaluation_ms.toFixed(2)} ms</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <Pagination
              total={data.total}
              offset={filters.offset}
              limit={filters.limit}
              itemLabel="calls"
              onPageChange={(offset) => onChangeFilters({ offset })}
            />
          </>
        )}
      </div>
    </div>
  );
}
