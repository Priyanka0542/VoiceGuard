import { useState } from "react";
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
  const [hovered, setHovered] = useState<string | null>(null);
  const total = Math.max(1, passCount + flagCount + blockCount);
  const radius = 44;
  const circumference = 2 * Math.PI * radius;

  const passLen = (passCount / total) * circumference;
  const flagLen = (flagCount / total) * circumference;
  const blockLen = (blockCount / total) * circumference;

  const centerText =
    hovered === "PASS"
      ? `${((passCount / total) * 100).toFixed(0)}%`
      : hovered === "FLAG"
        ? `${((flagCount / total) * 100).toFixed(0)}%`
        : hovered === "BLOCK"
          ? `${((blockCount / total) * 100).toFixed(0)}%`
          : `${passRate.toFixed(0)}%`;

  const centerSub = hovered ?? "SAFE";

  return (
    <div className="vg-card">
      <div className="vg-card-header">
        <h2 className="vg-card-title">Safety Compliance &amp; Verdict Split</h2>
        <span style={{ fontSize: 12, color: "var(--vg-text-secondary)" }}>
          Click a segment to inspect calls
        </span>
      </div>
      <div style={{ display: "flex", alignItems: "center", gap: 24, flexWrap: "wrap" }}>
        <svg width="122" height="122" viewBox="0 0 116 116" aria-label="Compliance donut chart">
          <circle cx="58" cy="58" r={radius} fill="none" stroke="#e9eff7" strokeWidth="14" />
          <circle
            cx="58"
            cy="58"
            r={radius}
            fill="none"
            stroke="#15803d"
            strokeWidth={hovered === "PASS" ? 17 : 14}
            strokeDasharray={`${passLen} ${circumference}`}
            transform="rotate(-90 58 58)"
            style={{ cursor: "pointer", transition: "stroke-width 0.15s ease" }}
            onMouseEnter={() => setHovered("PASS")}
            onMouseLeave={() => setHovered(null)}
            onClick={() => onFilterVerdict?.("PASS")}
          />
          <circle
            cx="58"
            cy="58"
            r={radius}
            fill="none"
            stroke="#d97706"
            strokeWidth={hovered === "FLAG" ? 17 : 14}
            strokeDasharray={`${flagLen} ${circumference}`}
            strokeDashoffset={-passLen}
            transform="rotate(-90 58 58)"
            style={{ cursor: "pointer", transition: "stroke-width 0.15s ease" }}
            onMouseEnter={() => setHovered("FLAG")}
            onMouseLeave={() => setHovered(null)}
            onClick={() => onFilterVerdict?.("FLAG")}
          />
          <circle
            cx="58"
            cy="58"
            r={radius}
            fill="none"
            stroke="#b91c1c"
            strokeWidth={hovered === "BLOCK" ? 17 : 14}
            strokeDasharray={`${blockLen} ${circumference}`}
            strokeDashoffset={-(passLen + flagLen)}
            transform="rotate(-90 58 58)"
            style={{ cursor: "pointer", transition: "stroke-width 0.15s ease" }}
            onMouseEnter={() => setHovered("BLOCK")}
            onMouseLeave={() => setHovered(null)}
            onClick={() => onFilterVerdict?.("BLOCK")}
          />
          <text x="58" y="55" textAnchor="middle" fontSize="16" fontWeight="700" fill="#0f2544">
            {centerText}
          </text>
          <text x="58" y="71" textAnchor="middle" fontSize="10" fontWeight="600" fill="#64748b">
            {centerSub}
          </text>
        </svg>

        <div style={{ flex: 1, minWidth: 190, display: "flex", flexDirection: "column", gap: 6 }}>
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
                padding: "6px 8px",
                borderRadius: 6,
                background: hovered === row.verdict ? "var(--vg-blue-50)" : "transparent",
                transition: "background-color 0.12s ease",
              }}
              onMouseEnter={() => setHovered(row.verdict)}
              onMouseLeave={() => setHovered(null)}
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
        <span style={{ fontSize: 12, color: "var(--vg-text-secondary)" }}>
          Click any category to filter
        </span>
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
              className={`vg-bar-row ${onFilterCategory ? "vg-bar-row-interactive" : ""}`}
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
