interface StatusBadgeProps {
  value: string;
}

export function StatusBadge({ value }: StatusBadgeProps) {
  const normalized = value.toUpperCase();
  return <span className={`vg-badge vg-badge-${normalized}`}>{value}</span>;
}
