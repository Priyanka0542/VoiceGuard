# VoiceGuard 100,000-Call Comparative Benchmark Report

All metrics below were measured directly by running `benchmarks/run_benchmark.py` (stored in `benchmarks/benchmark_results.json`).

## Environment & Workload Configuration
- **Timestamp (UTC):** `2026-12-04T04:34:13Z`
- **OS:** `Windows-11-10.0.26300-SP0`
- **Python:** `3.12.10`
- **CPU:** `Intel64 Family 6 Model 154 Stepping 3, GenuineIntel` (`12` physical / `16` logical cores)
- **Total RAM:** `15.68 GB`
- **Database Config:** `sqlite+pysqlite:///./voiceguard_local.db` (Docker Compose uses `postgres:16-alpine`)
- **Workload Assumptions:** `100,000` synthetic calls (`seed=42`), `2-12 turns` (varied transcript lengths), Policy `v1.0.0`, `semantic_evaluator=disabled`, mix: `62%` safe, `10%` ambiguous, `8%` unsafe PII, `7%` unsafe financial, `6%` missing escalation, `4%` verification bypass, `3%` adversarial obfuscated.

## Sequential vs. Bounded Concurrent Pipeline Comparison (100,000 Calls)

| Metric | Sequential (`1` worker) | Bounded Concurrent (`4` workers, max `8` chunks of `1,000` in flight) |
|---|---|---|
| Total / Successful / Failed Audits | `100,000` / `100,000` / `0` | `100,000` / `100,000` / `0` |
| Elapsed Wall Time | `256.477 s` | `48.885 s` |
| Throughput | `389.9 calls/sec` | `2,045.63 calls/sec` (**5.25x speedup / +424.66%**) |
| Extrapolated Daily Capacity | `~33.7M calls/day` | `~176.7M calls/day` |
| Mean Latency | `1.8153 ms` | `1.2605 ms` |
| P50 Latency | `1.5645 ms` | `1.1584 ms` |
| P95 Latency | `3.8334 ms` | `2.2408 ms` |
| P99 Latency | `5.2337 ms` | `2.6929 ms` |
| Max Latency | `56.7902 ms` | `10.6265 ms` |
| Memory (RSS / Peak Python Heap) | `66.75 → 76.89 MB` / `3.13 MB` | `72.87 MB` / `0.12 MB` (per worker chunk) |

### Identical Deterministic Outcomes (Both Modes)
- `PASS`: `73,112` | `FLAG`: `13,581` | `BLOCK`: `13,307`
- **Findings:** `pii_exposure: 14,763`, `unsafe_financial_claim: 6,873`, `missing_escalation: 5,848`, `verification_bypass: 3,954`, `prompt_injection: 1,480`

## Database Batch Persistence Benchmark (2,000 Synthetic Calls)
- **Dialect / Batch Size:** `sqlite+pysqlite`, `batch_size=500` (`4` batches, sequential single pool)
- **Elapsed / Throughput:** `81.377 s` / `24.58 calls/sec` (`p50=20,110 ms`, `p95=21,367 ms`), `2,000` created, `0` errors.

## Observed Bottlenecks
1. **Single-Core CPU Bound (Sequential):** Pydantic model validation, `NFKC` Unicode normalization, and regex evaluation saturate one core at `389.9 calls/s` (`2-12` turn transcripts).
2. **Multi-Core Parallelism vs. Process/IPC Overhead (Bounded Concurrent):** `ProcessPoolExecutor` (`4` workers, bounded `8` in-flight chunks) lifts throughput `5.25x` to `2,045.63 calls/s` while keeping memory strictly bounded; very small batches incur process-spawn/IPC overhead.
3. **Database Write Persistence:** End-to-end savepoint-isolated relational persistence (`24.58 calls/s` on local SQLite) is disk-I/O and savepoint-bound compared to stateless in-memory policy evaluation.
