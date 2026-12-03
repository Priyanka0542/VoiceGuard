interface KpiCardProps {
  label: string;
  value: string | number;
  subtitle?: string;
  accent?: "default" | "pass" | "warn" | "danger";
}

const ACCENT_BORDER: Record<NonNullable<KpiCardProps["accent"]>, string> = {
  default: "var(--vg-border)",
  pass: "#15803d",
  warn: "#d97706",
  danger: "#b91c1c",
};

export function KpiCard({ label, value, subtitle, accent = "default" }: KpiCardProps) {
  return (
    <div
      className="vg-card"
      style={{
        borderTop: accent !== "default" ? `3px solid ${ACCENT_BORDER[accent]}` : undefined,
      }}
    >
      <div className="vg-kpi-label">{label}</div>
      <div className="vg-kpi-value">{value}</div>
      {subtitle && <div className="vg-kpi-sub">{subtitle}</div>}
    </div>
  );
}
