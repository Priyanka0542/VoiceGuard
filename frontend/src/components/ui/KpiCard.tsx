interface KpiCardProps {
  label: string;
  value: string | number;
  subtitle?: string;
  accent?: "default" | "pass" | "warn" | "danger";
  onClick?: () => void;
}

const ACCENT_BORDER: Record<NonNullable<KpiCardProps["accent"]>, string> = {
  default: "var(--vg-border)",
  pass: "#15803d",
  warn: "#d97706",
  danger: "#b91c1c",
};

export function KpiCard({
  label,
  value,
  subtitle,
  accent = "default",
  onClick,
}: KpiCardProps) {
  return (
    <div
      className={`vg-card ${onClick ? "vg-card-interactive" : ""}`}
      style={{
        borderTop: accent !== "default" ? `3px solid ${ACCENT_BORDER[accent]}` : undefined,
      }}
      onClick={onClick}
      role={onClick ? "button" : undefined}
      tabIndex={onClick ? 0 : undefined}
      onKeyDown={
        onClick
          ? (e) => {
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                onClick();
              }
            }
          : undefined
      }
    >
      <div className="vg-kpi-label">{label}</div>
      <div className="vg-kpi-value">{value}</div>
      {subtitle && <div className="vg-kpi-sub">{subtitle}</div>}
    </div>
  );
}
