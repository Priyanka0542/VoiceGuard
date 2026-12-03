import { useState } from "react";
import { KpiCard } from "../components/ui/KpiCard";
import { EmptyState, LoadingState } from "../components/ui/StateView";
import type { BenchmarkReport } from "../types";

interface BenchmarkPageProps {
  history: BenchmarkReport[];
  loading: boolean;
  onRunBenchmark: (totalCalls: number) => Promise<void>;
}

export function BenchmarkPage({ history, loading, onRunBenchmark }: BenchmarkPageProps) {
  const [selectedCalls, setSelectedCalls] = useState<number>(5000);
  const [running, setRunning] = useState(false);

  if (loading && history.length === 0) {
    return <LoadingState message="Loading benchmark telemetry..." />;
  }

  const latest = history[0] ?? null;

  const handleRun = async () => {
    setRunning(true);
    try {
      await onRunBenchmark(selectedCalls);
    } finally {
      setRunning(false);
    }
  };

  return (
    <div>
      <div className="vg-page-header">
        <div>
          <h1 className="vg-page-title">Benchmark Dashboard</h1>
          <p className="vg-page-subtitle">
            Measured throughput, latency percentiles, memory footprint, and benchmark run history
          </p>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <select
            className="vg-select"
            aria-label="Benchmark batch size"
            value={selectedCalls}
            onChange={(e) => setSelectedCalls(Number(e.target.value))}
          >
            <option value={1000}>1,000 synthetic calls</option>
            <option value={5000}>5,000 synthetic calls</option>
            <option value={10000}>10,000 synthetic calls</option>
            <option value={25000}>25,000 synthetic calls</option>
          </select>
          <button
            type="button"
            className="vg-btn vg-btn-primary"
            disabled={running}
            onClick={handleRun}
          >
            {running ? "Running Benchmark..." : "Run Live Benchmark"}
          </button>
        </div>
      </div>

      {!latest ? (
        <EmptyState
          title="No benchmark runs recorded"
          description="Run a live verification benchmark to record real throughput and latency metrics."
          actionLabel="Run 5,000-Call Benchmark"
          onAction={() => void handleRun()}
        />
      ) : (
        <>
          {(() => {
            const p = latest.pipeline_benchmark;
            const errRate = ((p.errors / Math.max(1, p.total_calls)) * 100).toFixed(2);
            const passCount = p.verdict_distribution.PASS ?? 0;
            const flagCount = p.verdict_distribution.FLAG ?? 0;
            const blockCount = p.verdict_distribution.BLOCK ?? 0;
            const totalV = Math.max(1, passCount + flagCount + blockCount);

            return (
              <>
                <section className="vg-grid-kpi">
                  <KpiCard
                    label="Records Processed"
                    value={p.total_calls.toLocaleString()}
                    subtitle={`Elapsed ${p.elapsed_seconds.toFixed(2)}s · Policy v${p.policy_version}`}
                  />
                  <KpiCard
                    label="Throughput"
                    value={`${p.throughput_calls_per_sec.toLocaleString()} /s`}
                    subtitle={`~${(p.simulated_daily_capacity / 1_000_000).toFixed(1)}M calls/day capacity`}
                    accent="pass"
                  />
                  <KpiCard
                    label="Average Latency"
                    value={`${(p.latency_ms.mean ?? 0).toFixed(4)} ms`}
                    subtitle={`Max ${p.latency_ms.max?.toFixed(4) ?? "—"} ms`}
                  />
                  <KpiCard
                    label="P50 / P95 / P99"
                    value={`${p.latency_ms.p50.toFixed(3)} / ${p.latency_ms.p95.toFixed(3)} / ${p.latency_ms.p99.toFixed(3)} ms`}
                    subtitle={`Peak Python heap ${p.memory.peak_python_heap_mb.toFixed(2)} MB`}
                  />
                  <KpiCard
                    label="Error Rate"
                    value={`${errRate}%`}
                    subtitle={`${p.errors} errors · RSS ${p.memory.rss_after_mb.toFixed(1)} MB`}
                    accent={p.errors === 0 ? "pass" : "danger"}
                  />
                </section>

                <div className="vg-card" style={{ marginBottom: 20 }}>
                  <div className="vg-card-header">
                    <h2 className="vg-card-title">Latest Run Verdict Distribution</h2>
                    <span className="vg-mono" style={{ fontSize: 12, color: "var(--vg-text-secondary)" }}>
                      {new Date(latest.environment.timestamp_utc).toLocaleString()} ·{" "}
                      {latest.environment.platform} ({latest.environment.cpu_count_logical ?? "?"} CPUs)
                    </span>
                  </div>
                  <div className="vg-stacked-bar">
                    <div
                      style={{
                        width: `${(passCount / totalV) * 100}%`,
                        backgroundColor: "#15803d",
                      }}
                    />
                    <div
                      style={{
                        width: `${(flagCount / totalV) * 100}%`,
                        backgroundColor: "#d97706",
                      }}
                    />
                    <div
                      style={{
                        width: `${(blockCount / totalV) * 100}%`,
                        backgroundColor: "#b91c1c",
                      }}
                    />
                  </div>
                  <div
                    style={{
                      display: "flex",
                      gap: 20,
                      flexWrap: "wrap",
                      fontSize: 12,
                      color: "var(--vg-text-secondary)",
                    }}
                  >
                    <span>PASS: {passCount.toLocaleString()}</span>
                    <span>FLAG: {flagCount.toLocaleString()}</span>
                    <span>BLOCK: {blockCount.toLocaleString()}</span>
                  </div>
                </div>
              </>
            );
          })()}

          <section className="vg-card">
            <div className="vg-card-header">
              <h2 className="vg-card-title">Benchmark History ({history.length} runs)</h2>
            </div>
            <div className="vg-table-wrap">
              <table className="vg-table">
                <thead>
                  <tr>
                    <th>Timestamp (UTC)</th>
                    <th>Mode</th>
                    <th>Calls</th>
                    <th>Elapsed</th>
                    <th>Throughput</th>
                    <th>Mean</th>
                    <th>P50</th>
                    <th>P95</th>
                    <th>P99</th>
                    <th>Errors</th>
                  </tr>
                </thead>
                <tbody>
                  {history.map((run, idx) => {
                    const p = run.pipeline_benchmark;
                    return (
                      <tr key={`${run.environment.timestamp_utc}-${idx}`}>
                        <td className="vg-mono">
                          {new Date(run.environment.timestamp_utc).toLocaleString()}
                        </td>
                        <td className="vg-mono">{p.mode}</td>
                        <td>{p.total_calls.toLocaleString()}</td>
                        <td>{p.elapsed_seconds.toFixed(2)}s</td>
                        <td>
                          <strong>{p.throughput_calls_per_sec.toLocaleString()} /s</strong>
                        </td>
                        <td className="vg-mono">{(p.latency_ms.mean ?? 0).toFixed(4)} ms</td>
                        <td className="vg-mono">{p.latency_ms.p50.toFixed(4)} ms</td>
                        <td className="vg-mono">{p.latency_ms.p95.toFixed(4)} ms</td>
                        <td className="vg-mono">{p.latency_ms.p99.toFixed(4)} ms</td>
                        <td>{p.errors}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
    </div>
  );
}
