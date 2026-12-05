import { useState } from "react";
import { KpiCard } from "../components/ui/KpiCard";
import { EmptyState, LoadingState } from "../components/ui/StateView";
import type { BenchmarkReport, PipelineRunMetrics } from "../types";

interface BenchmarkPageProps {
  history: BenchmarkReport[];
  loading: boolean;
  onRunBenchmark: (totalCalls: number) => Promise<void>;
}

function RunSummaryCard({ title, run }: { title: string; run: PipelineRunMetrics }) {
  const errRate = ((run.failed_audits / Math.max(1, run.total_calls)) * 100).toFixed(2);
  return (
    <section className="vg-card">
      <div className="vg-card-header">
        <h2 className="vg-card-title">{title}</h2>
        <span className="vg-mono" style={{ fontSize: 12, color: "var(--vg-text-secondary)" }}>
          {run.workers} worker{run.workers > 1 ? "s" : ""}
          {run.max_in_flight_chunks ? ` · max ${run.max_in_flight_chunks} chunks in flight` : ""}
        </span>
      </div>
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(145px, 1fr))",
          gap: 12,
          fontSize: 13,
        }}
      >
        <div>
          <div className="vg-kpi-label">Throughput</div>
          <div style={{ fontWeight: 700, fontSize: 18, color: "var(--vg-navy-900)" }}>
            {run.throughput_calls_per_sec.toLocaleString()} /s
          </div>
          <div style={{ fontSize: 11, color: "var(--vg-text-secondary)" }}>
            Elapsed {run.elapsed_seconds.toFixed(2)}s
          </div>
        </div>
        <div>
          <div className="vg-kpi-label">Audits (OK / Fail)</div>
          <div style={{ fontWeight: 700, fontSize: 18 }}>
            {run.successful_audits.toLocaleString()} / {run.failed_audits}
          </div>
          <div style={{ fontSize: 11, color: "var(--vg-text-secondary)" }}>
            Error rate {errRate}%
          </div>
        </div>
        <div>
          <div className="vg-kpi-label">Avg / P50 Latency</div>
          <div className="vg-mono" style={{ fontWeight: 700, fontSize: 14, marginTop: 4 }}>
            {run.latency_ms.mean_ms.toFixed(4)} / {run.latency_ms.p50_ms.toFixed(4)} ms
          </div>
        </div>
        <div>
          <div className="vg-kpi-label">P95 / P99 Latency</div>
          <div className="vg-mono" style={{ fontWeight: 700, fontSize: 14, marginTop: 4 }}>
            {run.latency_ms.p95_ms.toFixed(4)} / {run.latency_ms.p99_ms.toFixed(4)} ms
          </div>
        </div>
        <div>
          <div className="vg-kpi-label">Memory (RSS / Heap)</div>
          <div className="vg-mono" style={{ fontWeight: 700, fontSize: 14, marginTop: 4 }}>
            {run.memory.rss_after_mb.toFixed(1)} / {run.memory.peak_python_heap_mb.toFixed(2)} MB
          </div>
        </div>
      </div>
    </section>
  );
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
            Reproducible sequential vs. bounded-concurrent throughput, latency percentiles, memory, and bottlenecks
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
          title="No comparative benchmark runs recorded"
          description="Run a live sequential + bounded-concurrent benchmark to capture real metrics."
          actionLabel="Run 5,000-Call Benchmark"
          onAction={() => void handleRun()}
        />
      ) : (
        <>
          <section className="vg-grid-kpi">
            <KpiCard
              label="Total Calls"
              value={latest.concurrent.total_calls.toLocaleString()}
              subtitle={`Success ${latest.concurrent.successful_audits.toLocaleString()} · Errors ${latest.concurrent.failed_audits}`}
            />
            <KpiCard
              label="Concurrent Throughput"
              value={`${latest.concurrent.throughput_calls_per_sec.toLocaleString()} /s`}
              subtitle={`${latest.comparison.speedup_factor}x vs sequential (${latest.sequential.throughput_calls_per_sec.toLocaleString()} /s)`}
              accent="pass"
            />
            <KpiCard
              label="Avg Latency (Seq / Conc)"
              value={`${latest.sequential.latency_ms.mean_ms.toFixed(3)} / ${latest.concurrent.latency_ms.mean_ms.toFixed(3)} ms`}
              subtitle={`Max concurrent ${latest.concurrent.latency_ms.max_ms.toFixed(3)} ms`}
            />
            <KpiCard
              label="Concurrent P50 / P95 / P99"
              value={`${latest.concurrent.latency_ms.p50_ms.toFixed(3)} / ${latest.concurrent.latency_ms.p95_ms.toFixed(3)} / ${latest.concurrent.latency_ms.p99_ms.toFixed(3)} ms`}
              subtitle={`Peak heap ${latest.concurrent.memory.peak_python_heap_mb.toFixed(2)} MB`}
            />
            <KpiCard
              label="Error Rate"
              value={`${((latest.concurrent.failed_audits / Math.max(1, latest.concurrent.total_calls)) * 100).toFixed(2)}%`}
              subtitle={`Policy v${latest.workload_assumptions.policy_version} · ${latest.workload_assumptions.transcript_turn_range}`}
              accent={latest.concurrent.failed_audits === 0 ? "pass" : "danger"}
            />
          </section>

          {(() => {
            const maxTp = Math.max(
              1,
              latest.sequential.throughput_calls_per_sec,
              latest.concurrent.throughput_calls_per_sec
            );
            const maxLat = Math.max(
              0.1,
              latest.sequential.latency_ms.p99_ms,
              latest.concurrent.latency_ms.p99_ms
            );
            return (
              <div className="vg-grid-2">
                <section className="vg-card">
                  <div className="vg-card-header">
                    <h2 className="vg-card-title">Throughput Comparison (calls/sec)</h2>
                    <span className="vg-badge vg-badge-PASS">
                      {latest.comparison.speedup_factor}x speedup
                    </span>
                  </div>
                  <div className="vg-bar-list">
                    <div className="vg-bar-row">
                      <span>Sequential (1w)</span>
                      <div className="vg-bar-track">
                        <div
                          className="vg-bar-fill"
                          style={{
                            width: `${(latest.sequential.throughput_calls_per_sec / maxTp) * 100}%`,
                            backgroundColor: "#64748b",
                          }}
                        />
                      </div>
                      <strong style={{ textAlign: "right" }}>
                        {latest.sequential.throughput_calls_per_sec.toFixed(0)}
                      </strong>
                    </div>
                    <div className="vg-bar-row">
                      <span>Concurrent ({latest.concurrent.workers}w)</span>
                      <div className="vg-bar-track">
                        <div
                          className="vg-bar-fill"
                          style={{
                            width: `${(latest.concurrent.throughput_calls_per_sec / maxTp) * 100}%`,
                            backgroundColor: "#15803d",
                          }}
                        />
                      </div>
                      <strong style={{ textAlign: "right" }}>
                        {latest.concurrent.throughput_calls_per_sec.toFixed(0)}
                      </strong>
                    </div>
                  </div>
                </section>

                <section className="vg-card">
                  <div className="vg-card-header">
                    <h2 className="vg-card-title">Latency Percentiles (ms — lower is better)</h2>
                  </div>
                  <div className="vg-bar-list">
                    {[
                      {
                        label: "P50 (Seq / Conc)",
                        seq: latest.sequential.latency_ms.p50_ms,
                        conc: latest.concurrent.latency_ms.p50_ms,
                      },
                      {
                        label: "P95 (Seq / Conc)",
                        seq: latest.sequential.latency_ms.p95_ms,
                        conc: latest.concurrent.latency_ms.p95_ms,
                      },
                      {
                        label: "P99 (Seq / Conc)",
                        seq: latest.sequential.latency_ms.p99_ms,
                        conc: latest.concurrent.latency_ms.p99_ms,
                      },
                    ].map((row) => (
                      <div key={row.label} style={{ fontSize: 12 }}>
                        <div
                          style={{
                            display: "flex",
                            justifyContent: "space-between",
                            marginBottom: 4,
                          }}
                        >
                          <span>{row.label}</span>
                          <span className="vg-mono">
                            {row.seq.toFixed(3)} / <strong>{row.conc.toFixed(3)} ms</strong>
                          </span>
                        </div>
                        <div className="vg-bar-track" style={{ marginBottom: 4 }}>
                          <div
                            className="vg-bar-fill"
                            style={{
                              width: `${(row.seq / maxLat) * 100}%`,
                              backgroundColor: "#94a3b8",
                            }}
                          />
                        </div>
                        <div className="vg-bar-track">
                          <div
                            className="vg-bar-fill"
                            style={{
                              width: `${(row.conc / maxLat) * 100}%`,
                              backgroundColor: "#1d5fd6",
                            }}
                          />
                        </div>
                      </div>
                    ))}
                  </div>
                </section>
              </div>
            );
          })()}

          <div className="vg-grid-2">
            <RunSummaryCard title="Sequential Processing (1 Worker)" run={latest.sequential} />
            <RunSummaryCard
              title={`Bounded Concurrent Processing (${latest.concurrent.workers} Workers)`}
              run={latest.concurrent}
            />
          </div>

          <div className="vg-grid-2">
            <section className="vg-card">
              <div className="vg-card-header">
                <h2 className="vg-card-title">Observed Bottlenecks &amp; Comparison</h2>
              </div>
              <div style={{ fontSize: 13, marginBottom: 10 }}>
                <strong>Throughput Gain:</strong>{" "}
                {latest.comparison.throughput_gain_pct >= 0 ? "+" : ""}
                {latest.comparison.throughput_gain_pct}% ({latest.comparison.speedup_factor}x speedup)
              </div>
              <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13, color: "var(--vg-text-secondary)" }}>
                {latest.comparison.observed_bottlenecks.map((note, idx) => (
                  <li key={idx} style={{ marginBottom: 6 }}>
                    {note}
                  </li>
                ))}
              </ul>
            </section>

            <section className="vg-card">
              <div className="vg-card-header">
                <h2 className="vg-card-title">Environment &amp; Workload Assumptions</h2>
              </div>
              <div style={{ fontSize: 12, display: "grid", gap: 6 }}>
                <div>
                  <strong>OS / Python:</strong> {latest.environment.os} · Python{" "}
                  {latest.environment.python_version}
                </div>
                <div>
                  <strong>CPU / RAM:</strong> {latest.environment.cpu_model} (
                  {latest.environment.cpu_count_physical ?? "?"} physical /{" "}
                  {latest.environment.cpu_count_logical ?? "?"} logical cores) ·{" "}
                  {latest.environment.total_ram_gb} GB RAM
                </div>
                <div>
                  <strong>Database Config:</strong>{" "}
                  <span className="vg-mono">{latest.environment.database_config}</span>
                </div>
                <div>
                  <strong>Workload:</strong> {latest.workload_assumptions.transcript_turn_range} ·
                  Semantic: {latest.workload_assumptions.semantic_evaluator} · Seed{" "}
                  {latest.workload_assumptions.seed}
                </div>
              </div>
            </section>
          </div>

          <section className="vg-card">
            <div className="vg-card-header">
              <h2 className="vg-card-title">Benchmark History ({history.length} runs)</h2>
            </div>
            <div className="vg-table-wrap">
              <table className="vg-table">
                <thead>
                  <tr>
                    <th>Timestamp (UTC)</th>
                    <th>Calls</th>
                    <th>Seq /s</th>
                    <th>Conc /s</th>
                    <th>Workers</th>
                    <th>Speedup</th>
                    <th>Conc P50 / P95 / P99 (ms)</th>
                    <th>Errors</th>
                  </tr>
                </thead>
                <tbody>
                  {history.map((run, idx) => (
                    <tr key={`${run.environment.timestamp_utc}-${idx}`}>
                      <td className="vg-mono">
                        {new Date(run.environment.timestamp_utc).toLocaleString()}
                      </td>
                      <td>{run.concurrent.total_calls.toLocaleString()}</td>
                      <td>{run.sequential.throughput_calls_per_sec.toLocaleString()}</td>
                      <td>
                        <strong>{run.concurrent.throughput_calls_per_sec.toLocaleString()}</strong>
                      </td>
                      <td>{run.concurrent.workers}</td>
                      <td>{run.comparison.speedup_factor}x</td>
                      <td className="vg-mono">
                        {run.concurrent.latency_ms.p50_ms.toFixed(3)} /{" "}
                        {run.concurrent.latency_ms.p95_ms.toFixed(3)} /{" "}
                        {run.concurrent.latency_ms.p99_ms.toFixed(3)}
                      </td>
                      <td>{run.concurrent.failed_audits}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
    </div>
  );
}
