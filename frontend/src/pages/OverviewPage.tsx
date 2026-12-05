import { useState } from "react";
import { ViolationBreakdownCard, VerdictDonutCard } from "../components/ui/DistributionCharts";
import { KpiCard } from "../components/ui/KpiCard";
import { EmptyState, LoadingState } from "../components/ui/StateView";
import { StatusBadge } from "../components/ui/StatusBadge";
import type { AnalyticsOverview } from "../types";

interface OverviewPageProps {
  overview: AnalyticsOverview | null;
  loading: boolean;
  onFilterVerdict: (verdict: string) => void;
  onFilterCategory: (category: string) => void;
  onOpenCall: (externalCallId: string, policyVersion: string) => void;
}

export function OverviewPage({
  overview,
  loading,
  onFilterVerdict,
  onFilterCategory,
  onOpenCall,
}: OverviewPageProps) {
  const [recentFilter, setRecentFilter] = useState<string>("ALL");

  if (loading && !overview) {
    return <LoadingState message="Loading safety overview analytics..." />;
  }
  if (!overview || overview.audited_calls === 0) {
    return (
      <EmptyState
        title="No audited calls yet"
        description="Submit a conversation via Audit Test Call or load sample data to view safety metrics."
      />
    );
  }

  const recentRows =
    recentFilter === "ALL"
      ? overview.recent_activity
      : overview.recent_activity.filter((r) => r.verdict === recentFilter);

  return (
    <div>
      <div className="vg-page-header">
        <div>
          <h1 className="vg-page-title">Overview Dashboard</h1>
          <p className="vg-page-subtitle">
            Continuous compliance monitoring under active policy{" "}
            <span className="vg-mono">v{overview.active_policy_version}</span> · Click any metric or chart to drill down
          </p>
        </div>
      </div>

      <section className="vg-grid-kpi" aria-label="Safety KPI summary">
        <KpiCard
          label="Total Calls"
          value={overview.total_calls.toLocaleString()}
          subtitle={`${overview.audited_calls.toLocaleString()} total audit runs`}
          onClick={() => onFilterVerdict("")}
        />
        <KpiCard
          label="Safe Calls (PASS)"
          value={overview.pass_count.toLocaleString()}
          subtitle={`${overview.pass_rate.toFixed(1)}% safety compliance`}
          accent="pass"
          onClick={() => onFilterVerdict("PASS")}
        />
        <KpiCard
          label="Violations (FLAG / BLOCK)"
          value={overview.violation_calls.toLocaleString()}
          subtitle={`${overview.total_findings.toLocaleString()} total rule findings`}
          accent="warn"
          onClick={() => onFilterVerdict("FLAG")}
        />
        <KpiCard
          label="Critical Violations"
          value={overview.critical_violations.toLocaleString()}
          subtitle={`${overview.block_count.toLocaleString()} blocked conversations`}
          accent="danger"
          onClick={() => onFilterVerdict("BLOCK")}
        />
        <KpiCard
          label="Evaluation Latency"
          value={`${overview.avg_evaluation_ms.toFixed(2)} ms`}
          subtitle={`p95: ${overview.p95_evaluation_ms.toFixed(2)} ms · Avg risk ${overview.avg_risk_score.toFixed(1)}/100`}
        />
      </section>

      <div className="vg-grid-2">
        <VerdictDonutCard
          passCount={overview.pass_count}
          flagCount={overview.flag_count}
          blockCount={overview.block_count}
          passRate={overview.pass_rate}
          onFilterVerdict={onFilterVerdict}
        />

        <ViolationBreakdownCard
          categories={overview.category_breakdown}
          severities={overview.severity_breakdown}
          onFilterCategory={onFilterCategory}
        />
      </div>

      {overview.top_rules.length > 0 && (
        <section className="vg-card" style={{ marginBottom: 20 }}>
          <div className="vg-card-header" style={{ marginBottom: 10 }}>
            <h2 className="vg-card-title">Most Frequently Triggered Rules</h2>
          </div>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
            {overview.top_rules.map((r) => (
              <span
                key={r.rule_id}
                className="vg-mono"
                style={{
                  padding: "6px 10px",
                  borderRadius: 8,
                  border: "1px solid var(--vg-border)",
                  background: "var(--vg-surface-subtle)",
                  fontSize: 12,
                }}
              >
                <strong>{r.rule_id}</strong> · {r.count} hits
              </span>
            ))}
          </div>
        </section>
      )}

      <section className="vg-card">
        <div className="vg-card-header">
          <div>
            <h2 className="vg-card-title">Recent Audit Activity</h2>
            <span style={{ fontSize: 12, color: "var(--vg-text-secondary)" }}>
              Click any row to inspect masked transcript and recommended actions
            </span>
          </div>

          <div className="vg-pill-group" role="group" aria-label="Filter recent activity">
            {["ALL", "PASS", "FLAG", "BLOCK"].map((v) => (
              <button
                key={v}
                type="button"
                className="vg-pill-btn"
                aria-pressed={recentFilter === v}
                onClick={() => setRecentFilter(v)}
              >
                {v}
              </button>
            ))}
          </div>
        </div>

        {recentRows.length === 0 ? (
          <div className="vg-state-box" style={{ padding: 24 }}>
            No recent calls matched {recentFilter}.
          </div>
        ) : (
          <div className="vg-table-wrap">
            <table className="vg-table vg-table-clickable">
              <thead>
                <tr>
                  <th>Call ID</th>
                  <th>Agent</th>
                  <th>Policy</th>
                  <th>Verdict</th>
                  <th>Severity</th>
                  <th>Risk Score</th>
                  <th>Findings</th>
                  <th>Timestamp</th>
                </tr>
              </thead>
              <tbody>
                {recentRows.map((item) => (
                  <tr
                    key={`${item.id}-${item.policy_version}`}
                    onClick={() => onOpenCall(item.external_call_id, item.policy_version)}
                  >
                    <td className="vg-mono">{item.external_call_id}</td>
                    <td>{item.agent_id}</td>
                    <td className="vg-mono">v{item.policy_version}</td>
                    <td>
                      <StatusBadge value={item.verdict} />
                    </td>
                    <td>
                      <StatusBadge value={item.highest_severity} />
                    </td>
                    <td>
                      <div className="vg-risk-cell">
                        <div className="vg-risk-track">
                          <div
                            className="vg-risk-fill"
                            style={{
                              width: `${item.risk_score}%`,
                              backgroundColor:
                                item.risk_score >= 75
                                  ? "#b91c1c"
                                  : item.risk_score >= 30
                                    ? "#d97706"
                                    : "#15803d",
                            }}
                          />
                        </div>
                        <span>{item.risk_score}</span>
                      </div>
                    </td>
                    <td>{item.finding_count}</td>
                    <td className="vg-mono">{new Date(item.created_at).toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
