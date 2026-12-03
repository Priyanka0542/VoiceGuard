import { KpiCard } from "../components/ui/KpiCard";
import { EmptyState, ErrorState, LoadingState } from "../components/ui/StateView";
import { StatusBadge } from "../components/ui/StatusBadge";
import type { CallDetailResponse } from "../types";

interface CallDetailsPageProps {
  detail: CallDetailResponse | null;
  loading: boolean;
  error: string | null;
  onBackToExplorer: () => void;
}

export function CallDetailsPage({
  detail,
  loading,
  error,
  onBackToExplorer,
}: CallDetailsPageProps) {
  if (loading) {
    return <LoadingState message="Loading conversation transcript and audit findings..." />;
  }
  if (error) {
    return <ErrorState message={error} onRetry={onBackToExplorer} />;
  }
  if (!detail) {
    return (
      <EmptyState
        title="No call selected"
        description="Select a conversation from Overview or Calls Explorer to inspect its transcript, violations, and recommended actions."
        actionLabel="Browse Calls Explorer"
        onAction={onBackToExplorer}
      />
    );
  }

  const flaggedTurns = new Set(
    detail.audit.findings
      .map((f) => f.turn_index)
      .filter((idx): idx is number => idx !== null)
  );

  return (
    <div>
      <div className="vg-page-header">
        <div>
          <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
            <h1 className="vg-page-title vg-mono">{detail.external_call_id}</h1>
            <StatusBadge value={detail.audit.verdict} />
            <StatusBadge value={detail.audit.highest_severity} />
          </div>
          <p className="vg-page-subtitle">
            Agent: <strong>{detail.agent_id}</strong> · Started:{" "}
            {new Date(detail.started_at).toLocaleString()} · Payload SHA-256:{" "}
            <span className="vg-mono">{detail.payload_hash.slice(0, 20)}...</span>
          </p>
        </div>
        <button type="button" className="vg-btn vg-btn-secondary" onClick={onBackToExplorer}>
          ← Back to Calls Explorer
        </button>
      </div>

      <section className="vg-grid-kpi">
        <KpiCard label="Audit Verdict" value={detail.audit.verdict} subtitle={`Risk ${detail.audit.risk_score}/100`} />
        <KpiCard
          label="Policy Version"
          value={`v${detail.audit.policy_version}`}
          subtitle={`Semantic evaluator: ${detail.audit.semantic_status}`}
        />
        <KpiCard
          label="Violations Detected"
          value={detail.audit.finding_count}
          subtitle={`Highest severity: ${detail.audit.highest_severity}`}
          accent={detail.audit.highest_severity === "CRITICAL" ? "danger" : "default"}
        />
        <KpiCard
          label="Turns / Duration"
          value={`${detail.turn_count} turns`}
          subtitle={`${detail.duration_seconds.toFixed(1)}s · Audit ${detail.audit.evaluation_ms.toFixed(2)} ms`}
        />
      </section>

      <div className={`vg-action-banner vg-action-banner-${detail.audit.verdict}`}>
        <strong>Recommended Action:</strong> {detail.audit.recommended_action}
      </div>

      <div className="vg-grid-2">
        <section className="vg-card">
          <div className="vg-card-header">
            <h2 className="vg-card-title">
              Detected Violations ({detail.audit.findings.length})
            </h2>
          </div>
          {detail.audit.findings.length === 0 ? (
            <EmptyState
              title="Zero policy violations"
              description="All deterministic safety detectors and cross-turn invariants passed."
            />
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
              {detail.audit.findings.map((f, idx) => (
                <article
                  key={`${f.rule_id}-${idx}`}
                  style={{
                    border: "1px solid var(--vg-border)",
                    borderRadius: 8,
                    padding: 14,
                    background: "var(--vg-surface-subtle)",
                  }}
                >
                  <div
                    style={{
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "space-between",
                      gap: 8,
                      marginBottom: 8,
                    }}
                  >
                    <span className="vg-mono" style={{ fontWeight: 700 }}>
                      {f.rule_id} · Policy v{detail.audit.policy_version}
                      {f.turn_index !== null ? ` · Turn #${f.turn_index}` : ""}
                    </span>
                    <StatusBadge value={f.severity} />
                  </div>
                  <div style={{ fontSize: 13, marginBottom: 6 }}>
                    <strong>Category:</strong> {f.category}
                  </div>
                  <div style={{ fontSize: 13, marginBottom: 8 }}>
                    <strong>Explanation:</strong> {f.explanation}
                  </div>
                  <div
                    className="vg-mono"
                    style={{
                      fontSize: 12,
                      padding: "6px 8px",
                      background: "var(--vg-surface)",
                      border: "1px solid var(--vg-border)",
                      borderRadius: 6,
                      marginBottom: 8,
                    }}
                  >
                    Evidence: {f.evidence_snippet}
                  </div>
                  <div style={{ fontSize: 12, color: "var(--vg-navy-900)" }}>
                    <strong>Recommended Action:</strong> {f.recommended_action}
                  </div>
                </article>
              ))}
            </div>
          )}
        </section>

        <section className="vg-card">
          <div className="vg-card-header">
            <h2 className="vg-card-title">Conversation Transcript (Privacy Masked)</h2>
            <span style={{ fontSize: 12, color: "var(--vg-text-secondary)" }}>
              Highlighted turns triggered violations
            </span>
          </div>

          <div className="vg-transcript">
            {detail.turns.map((turn) => {
              const isFlagged = flaggedTurns.has(turn.turn_index);
              return (
                <div
                  key={turn.event_id}
                  className={`vg-msg vg-msg-${turn.speaker} ${isFlagged ? "vg-msg-flagged" : ""}`}
                >
                  <div className="vg-msg-meta">
                    <span>
                      {turn.speaker === "customer"
                        ? "CUSTOMER"
                        : turn.speaker === "agent"
                          ? "VOICE AGENT"
                          : "SYSTEM"}{" "}
                      · Turn #{turn.turn_index}
                    </span>
                    <span className="vg-mono" style={{ fontWeight: 400 }}>
                      +{turn.timestamp_offset_ms} ms
                    </span>
                  </div>
                  <div style={{ fontSize: 13 }}>{turn.text}</div>
                </div>
              );
            })}
          </div>
        </section>
      </div>
    </div>
  );
}
