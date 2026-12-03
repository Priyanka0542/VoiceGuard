interface LoadingStateProps {
  message?: string;
}

export function LoadingState({ message = "Loading data..." }: LoadingStateProps) {
  return (
    <div className="vg-card vg-state-box" role="status" aria-live="polite">
      {message}
    </div>
  );
}

interface EmptyStateProps {
  title: string;
  description?: string;
  actionLabel?: string;
  onAction?: () => void;
}

export function EmptyState({ title, description, actionLabel, onAction }: EmptyStateProps) {
  return (
    <div className="vg-card vg-state-box">
      <div style={{ fontWeight: 700, color: "var(--vg-navy-900)", marginBottom: 4 }}>{title}</div>
      {description && <div style={{ fontSize: 13, marginBottom: 12 }}>{description}</div>}
      {actionLabel && onAction && (
        <button type="button" className="vg-btn vg-btn-secondary" onClick={onAction}>
          {actionLabel}
        </button>
      )}
    </div>
  );
}

interface ErrorStateProps {
  message: string;
  onRetry?: () => void;
}

export function ErrorState({ message, onRetry }: ErrorStateProps) {
  return (
    <div className="vg-alert-error" role="alert">
      <span>
        <strong>Error:</strong> {message}
      </span>
      {onRetry && (
        <button type="button" className="vg-btn vg-btn-secondary" onClick={onRetry}>
          Retry
        </button>
      )}
    </div>
  );
}
