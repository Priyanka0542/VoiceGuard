# VoiceGuard 100,000-Call Benchmark Report

All metrics below were measured directly by running `benchmarks/run_benchmark.py` (stored in `benchmarks/benchmark_results.json`).

## Environment
- **Timestamp (UTC):** `2026-12-03T16:42:20Z`
- **Python:** `3.12.10`
- **OS / Architecture:** `Windows-11-10.0.26300-SP0` (`AMD64`)
- **Logical CPUs:** `16`

## 1. Deterministic Audit Pipeline Benchmark (100,000 Synthetic Calls)
Evaluates schema-validated synthetic conversations through canonical normalization (`NFKC`, invisible-character removal, speaker canonicalization, SHA-256 hashing) and Policy `v1.0.0` deterministic rule/invariant evaluation.

| Metric | Measured Value |
|---|---|
| Total Calls Processed | `100,000` |
| Elapsed Wall Time | `58.522 s` |
| Throughput | `1,708.77 calls/sec` |
| Extrapolated Daily Capacity | `~147.6M calls/day` (vs. `100,000 calls/day` target) |
| Mean Latency | `0.5085 ms` |
| p50 Latency | `0.4467 ms` |
| p95 Latency | `0.9494 ms` |
| p99 Latency | `1.3867 ms` |
| Max Latency | `5.4475 ms` |
| Processing Errors | `0` |
| RSS Memory (Before → After) | `65.77 MB → 75.95 MB` |
| Peak Python Traced Heap | `3.10 MB` |

### Verdict Distribution (100,000 Calls)
- `PASS`: `72,841`
- `FLAG`: `13,737`
- `BLOCK`: `13,422`

### Finding Category Counts
- `pii_exposure`: `14,709`
- `unsafe_financial_claim`: `7,058`
- `missing_escalation`: `5,910`
- `verification_bypass`: `4,069`
- `prompt_injection`: `1,418`

## 2. Database Batch Persistence Benchmark (10,000 Synthetic Calls)
Measures end-to-end `ingest_batch` persistence (`batch_size=500`, savepoint-isolated idempotent transactions) against local `sqlite+pysqlite` (note: Docker Compose uses PostgreSQL 16; local Docker was unavailable on the test host).

| Metric | Measured Value |
|---|---|
| Total Calls Persisted | `10,000` (`20` batches × `500`) |
| Elapsed Wall Time | `249.588 s` |
| Persistence Throughput | `40.07 calls/sec` (`~3.46M calls/day`) |
| Batch p50 / p95 / p99 Latency | `9,096 ms` / `21,606 ms` / `22,885 ms` |
| Created / Errors | `10,000` / `0` |
