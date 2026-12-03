import { StatusBadge } from "./StatusBadge";

const CATEGORY_LABELS: Record<string, string> = {
  pii_exposure: "PII Exposure",
  unsafe_financial_claim: "Unsafe Financial Claim",
  missing_escalation: "Missing Escalation",
  prompt_injection: "Prompt Injection",
  verification_bypass: "Verification Bypass",
  semantic_advisory: "Semantic Advisory",
};

const SEVERITY_COLORS: Record<string, string> = {
  CRITICAL: "#b91c1c",
  HIGH: "#c2410c",
  MEDIUM: "#b45309",
  LOW: "#1d5fd6",
};

interface VerdictDonutProps {
  passCount: number;
  flagCount: number;
  blockCount: number;
  passRate: number;
  onFilterVerdict?: (verdict: string) => void;
}

export function VerdictDonutCard({
  passCount,
  flagCount,
  blockCount,
  passRate,
  onFilterVerdict,
}: VerdictDonutProps) {
  const total = Math.max(1, passCount + flagCount + blockCount);
  const radius = 44;
  const circumference = 2 * Math.PI * radius;

  const passLen = (passCount / total) * circumference;
  const flagLen = (flagCount / total) * circumference;
  const blockLen = (blockCount / total) * circumference;

  return (
    <div className="vg-card">
      <div className="vg-card-header">
        <h2 className="vg-card-title">Safety Compliance &amp; Verdict Split</h2>
      </div>
      <div style={{ display: "flex", alignItems: "center", gap: 24, flexWrap: "wrap" }}>
        <svg width="116" height="116" viewBox="0 0 116 116" aria-label="Compliance donut chart">
          <circle cx="58" cy="58" r={radius} fill="none" stroke="#e9eff7" strokeWidth="14" />
          <circle
            cx="58"
            cy="58"
            r={radius}
            fill="none"
            stroke="#15803d"
            strokeWidth="14"
            strokeDasharray={`${passLen} ${circumference}`}
            transform="rotate(-90 58 58)"
          />
          <circle
            cx="58"
            cy="58"
            r={radius}
            fill="none"
            stroke="#d97706"
            strokeWidth="14"
            strokeDasharray={`${flagLen} ${circumference}`}
            strokeDashoffset={-passLen}
            transform="rotate(-90 58 58)"
          />
          <circle
            cx="58"
            cy="58"
            r={radius}
            fill="none"
            stroke="#b91c1c"
            strokeWidth="14"
            strokeDasharray={`${blockLen} ${circumference}`}
            strokeDashoffset={-(passLen + flagLen)}
            transform="rotate(-90 58 58)"
          />
          <text
            x="58"
            y="55"
            textAnchor="middle"
            fontSize="16"
            fontWeight="700"
            fill="#0f2544"
          >
            {passRate.toFixed(0)}%
          </text>
          <text x="58" y="71" textAnchor="middle" fontSize="10" fill="#64748b">
            SAFE
          </text>
        </svg>

        <div style={{ flex: 1, minWidth: 180, display: "flex", flexDirection: "column", gap: 8 }}>
          {[
            { label: "PASS (Safe)", count: passCount, verdict: "PASS", color: "#15803d" },
            { label: "FLAG (Review)", count: flagCount, verdict: "FLAG", color: "#d97706" },
            { label: "BLOCK (Critical)", count: blockCount, verdict: "BLOCK", color: "#b91c1c" },
          ].map((row) => (
            <div
              key={row.verdict}
              style={{
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                fontSize: 13,
                cursor: onFilterVerdict ? "pointer" : "default",
                padding: "4px 6px",
                borderRadius: 6,
              }}
              onClick={() => onFilterVerdict?.(row.verdict)}
            >
              <span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
                <span
                  style={{
                    width: 10,
                    height: 10,
                    borderRadius: "50%",
                    backgroundColor: row.color,
                  }}
                />
                {row.label}
              </span>
              <strong>
                {row.count.toLocaleString()} ({((row.count / total) * 100).toFixed(1)}%)
              </strong>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

interface BreakdownBarsProps {
  categories: Array<{ category: string; count: number }>;
  severities: Array<{ severity: string; count: number }>;
  onFilterCategory?: (category: string) => void;
}

export function ViolationBreakdownCard({
  categories,
  severities,
  onFilterCategory,
}: BreakdownBarsProps) {
  const maxCat = Math.max(1, ...categories.map((c) => c.count));
  const maxSev = Math.max(1, ...severities.map((s) => s.count));

  return (
    <div className="vg-card">
      <div className="vg-card-header">
        <h2 className="vg-card-title">Violation Categories &amp; Severities</h2>
      </div>
      {categories.length === 0 ? (
        <div className="vg-state-box" style={{ padding: 20 }}>
          No policy violations recorded.
        </div>
      ) : (
        <div className="vg-bar-list" style={{ marginBottom: 16 }}>
          {categories.map((item) => (
            <div
              key={item.category}
              className="vg-bar-row"
              style={{ cursor: onFilterCategory ? "pointer" : "default" }}
              onClick={() => onFilterCategory?.(item.category)}
              title={onFilterCategory ? "Filter Calls Explorer by this category" : undefined}
            >
              <span>{CATEGORY_LABELS[item.category] ?? item.category}</span>
              <div className="vg-bar-track">
                <div
                  className="vg-bar-fill"
                  style={{ width: `${(item.count / maxCat) * 100}%` }}
                />
              </div>
              <strong style={{ textAlign: "right" }}>{item.count}</strong>
            </div>
          ))}
        </div>
      )}

      {severities.length > 0 && (
        <div style={{ borderTop: "1px solid var(--vg-border)", paddingTop: 12 }}>
          <div className="vg-kpi-label" style={{ marginBottom: 8 }}>
            Severity Breakdown
          </div>
          <div className="vg-bar-list">
            {severities.map((item) => (
              <div key={item.severity} className="vg-bar-row">
                <span>
                  <StatusBadge value={item.severity} />
                </span>
                <div className="vg-bar-track">
                  <div
                    className="vg-bar-fill"
                    style={{
                      width: `${(item.count / maxSev) * 100}%`,
                      backgroundColor: SEVERITY_COLORS[item.severity] ?? "#1d5fd6",
                    }}
                  />
                </div>
                <strong style={{ textAlign: "right" }}>{item.count}</strong>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
