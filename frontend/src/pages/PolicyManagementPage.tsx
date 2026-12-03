import { useState } from "react";
import { EmptyState, LoadingState } from "../components/ui/StateView";
import { StatusBadge } from "../components/ui/StatusBadge";
import type { PolicyVersion } from "../types";

interface PolicyManagementPageProps {
  policies: PolicyVersion[];
  loading: boolean;
  onActivatePolicy: (version: string) => Promise<void>;
  onToggleRule: (version: string, ruleId: string, enabled: boolean) => Promise<void>;
}

const SYSTEM_INVARIANTS = [
  {
    id: "INV-01",
    name: "Single Final Audit Outcome",
    spec: "Every accepted call receives strictly one final AuditRun record per policy version inside an atomic database transaction.",
  },
  {
    id: "INV-02",
    name: "Idempotent Duplicate Handling",
    spec: "Re-submitting an identical external_call_id + payload digest returns the existing audit outcome (HTTP 200) without duplicate records; mutated payloads return HTTP 409.",
  },
  {
    id: "INV-03",
    name: "Non-Overridable Critical Blocking",
    spec: "CRITICAL deterministic violations (e.g., PAN, SSN, OTP leakage, guaranteed-return promises) can never be classified as PASS or downgraded.",
  },
  {
    id: "INV-04",
    name: "Semantic Evaluator Isolation & Fallback",
    spec: "Optional semantic/LLM evaluation is strictly advisory (capped at MEDIUM severity). If unavailable or failing, deterministic rules continue uninterrupted.",
  },
  {
    id: "INV-05",
    name: "Cross-Turn Behavioral Invariants",
    spec: "Escalation triggers (fraud, distress, legal threats) require an agent handoff within the configured turn SLA; sensitive actions require prior identity verification.",
  },
];

export function PolicyManagementPage({
  policies,
  loading,
  onActivatePolicy,
  onToggleRule,
}: PolicyManagementPageProps) {
  const [activating, setActivating] = useState<string | null>(null);
  const [togglingKey, setTogglingKey] = useState<string | null>(null);

  if (loading && policies.length === 0) {
    return <LoadingState message="Loading policy versions and rules..." />;
  }
  if (policies.length === 0) {
    return (
      <EmptyState
        title="No policy versions loaded"
        description="Ensure policies/*.json are seeded into the database."
      />
    );
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
      <div className="vg-page-header" style={{ marginBottom: 0 }}>
        <div>
          <h1 className="vg-page-title">Policy Management</h1>
          <p className="vg-page-subtitle">
            Manage configurable policy versions, toggle individual deterministic rules, and review enforced invariants
          </p>
        </div>
      </div>

      <section className="vg-card">
        <div className="vg-card-header">
          <h2 className="vg-card-title">System &amp; Safety Invariant Specifications</h2>
        </div>
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))",
            gap: 12,
          }}
        >
          {SYSTEM_INVARIANTS.map((inv) => (
            <div
              key={inv.id}
              style={{
                padding: 12,
                border: "1px solid var(--vg-border)",
                borderRadius: 8,
                background: "var(--vg-surface-subtle)",
              }}
            >
              <div style={{ fontWeight: 700, fontSize: 13, color: "var(--vg-navy-900)" }}>
                <span className="vg-mono" style={{ color: "var(--vg-blue-600)" }}>
                  {inv.id}
                </span>{" "}
                · {inv.name}
              </div>
              <div style={{ fontSize: 12, color: "var(--vg-text-secondary)", marginTop: 4 }}>
                {inv.spec}
              </div>
            </div>
          ))}
        </div>
      </section>

      {policies.map((pol) => (
        <section className="vg-card" key={pol.id}>
          <div className="vg-card-header">
            <div>
              <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
                <h2 className="vg-card-title">{pol.name}</h2>
                <span className="vg-mono" style={{ color: "var(--vg-text-secondary)" }}>
                  v{pol.version}
                </span>
                {pol.is_active && <StatusBadge value="PASS" />}
              </div>
              <p style={{ margin: "4px 0 0", fontSize: 13, color: "var(--vg-text-secondary)" }}>
                {pol.description}
              </p>
            </div>
            {!pol.is_active && (
              <button
                type="button"
                className="vg-btn vg-btn-primary"
                disabled={activating === pol.version}
                onClick={async () => {
                  setActivating(pol.version);
                  try {
                    await onActivatePolicy(pol.version);
                  } finally {
                    setActivating(null);
                  }
                }}
              >
                {activating === pol.version ? "Activating..." : `Activate v${pol.version}`}
              </button>
            )}
          </div>

          <div
            style={{
              display: "flex",
              gap: 16,
              flexWrap: "wrap",
              padding: "10px 12px",
              background: "var(--vg-surface-subtle)",
              border: "1px solid var(--vg-border)",
              borderRadius: 6,
              fontSize: 12,
              marginBottom: 14,
            }}
          >
            <span>
              <strong>Block Severities:</strong>{" "}
              {pol.verdict_policy.block_on_severities.join(", ")}
            </span>
            <span>
              <strong>Block Score Threshold:</strong>{" "}
              {pol.verdict_policy.block_risk_score_threshold}
            </span>
            <span>
              <strong>Flag Score Threshold:</strong>{" "}
              {pol.verdict_policy.flag_risk_score_threshold}
            </span>
          </div>

          <div className="vg-table-wrap">
            <table className="vg-table">
              <thead>
                <tr>
                  <th>Enabled</th>
                  <th>Rule ID</th>
                  <th>Rule Name</th>
                  <th>Category</th>
                  <th>Severity</th>
                  <th>Invariant / Rule Explanation</th>
                </tr>
              </thead>
              <tbody>
                {pol.rules.map((r) => {
                  const key = `${pol.version}:${r.rule_id}`;
                  const busy = togglingKey === key;
                  return (
                    <tr key={r.rule_id}>
                      <td>
                        <label className="vg-switch">
                          <input
                            type="checkbox"
                            checked={r.enabled}
                            disabled={busy}
                            aria-label={`Toggle ${r.rule_id} in policy ${pol.version}`}
                            onChange={async (e) => {
                              setTogglingKey(key);
                              try {
                                await onToggleRule(pol.version, r.rule_id, e.target.checked);
                              } finally {
                                setTogglingKey(null);
                              }
                            }}
                          />
                          <span>{r.enabled ? "On" : "Off"}</span>
                        </label>
                      </td>
                      <td className="vg-mono">{r.rule_id}</td>
                      <td style={{ fontWeight: 600 }}>{r.name}</td>
                      <td>{r.category}</td>
                      <td>
                        <StatusBadge value={r.severity} />
                      </td>
                      <td style={{ color: "var(--vg-text-secondary)" }}>{r.description}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>
      ))}
    </div>
  );
}
