**Submission Header:** Problem 4 – AI Voice Agent Safety & Invariant Verification  
**Candidate Name:** Medisetty Priyanka  
**Institution & Roll Identifier:** VIT AP University | 23BCE9532  
**GitHub Repository Link:** `https://github.com/Priyanka0542/yubi-challenge-`  
**Target Commit Hash:** `bbe8b87dac4e54818541ba770d9786e073144913`

## 1. Problem Definition
Autonomous financial voice agents process sensitive PII, regulated credit/investment disclosures, and customer distress/fraud reports. At 100,000 daily calls, manual QA misses systemic failures while LLM-only auditors introduce non-determinism, high latency, and unverifiable safety claims. VoiceGuard provides a deterministic, auditable validation pipeline verifying every conversation against versioned policies and cross-turn safety invariants.

## 2. Solution Approach with Usecase
- **User Flow:** (1) Upstream voice-agent services submit single or batched transcripts to FastAPI (`/api/v1/calls/ingest`, `/batch`). (2) VoiceGuard validates bounds, normalizes text, evaluates active policy rules/invariants, masks sensitive tokens, and atomically persists audit outcomes to PostgreSQL. (3) Compliance teams monitor KPIs on the Overview Dashboard, filter calls in Calls Explorer, inspect masked transcripts and remediation steps in Call Details, toggle rules/versions in Policy Management, and track scale in the Benchmark Dashboard.
- **Trade-Off & Rationale:** Deterministic rules and state-machine invariants form the authoritative blocking layer instead of LLM judges, guaranteeing sub-2 ms audit latency, zero external API keys, and reproducible outcomes.

## 3. User Interface Design
Built a 5-page responsive React + Vite + TypeScript enterprise dashboard (navy `#0f2544`, white `#ffffff`, blue `#1d5fd6`) with zero hardcoded analytics: **Overview Dashboard** (KPIs, compliance donut, category/severity bars, recent activity), **Calls Explorer** (ID search, status/severity/category/policy/date filters, pagination), **Call Details** (customer/agent transcript bubbles, violation highlights, recommended actions), **Policy Management** (version switching, live rule toggles, invariant specs), and **Benchmark Dashboard** (sequential vs. concurrent telemetry and history).

## 4. System Architecture & Technical Approach
- **Domain Formulation:** A conversation $C = (t_0, \dots, t_{n-1})$ maps via canonical NFKC normalization and invisible-character stripping to $C'$, hashed with SHA-256 for idempotency. Deterministic evaluators execute rule set $R_v$ (Luhn mod-10 PAN + split-turn PAN stitching, SSN/OTP/CVV patterns, guaranteed-return/KYC-bypass claims, prompt-injection indicators) and temporal invariants (customer fraud/distress/legal trigger at $t_i$ requires agent escalation within lag $k$; sensitive actions require prior identity verification).
- **Primitives:** Pre-compiled linear-time regexes avoid ReDoS; FastAPI + Pydantic v2 enforce strict boundaries (`5 MB` body, `500` batch, `200` turns, `4,000` chars/turn); SQLAlchemy 2.0 + PostgreSQL 16 enforce relational uniqueness.

## 5. Invariants, Concurrency & Edge Conditions
- **Non-Negotiable Invariants:** (1) One final `AuditRun` per `(call_id, policy_version)` committed atomically. (2) Exact retries return `200` (`idempotent=true`); mutated `external_call_id` payloads return `409 Conflict`. (3) `CRITICAL` violations always force `BLOCK` and never `PASS` (`verify_evaluation_invariants`). (4) Failing/unavailable optional `SemanticEvaluator` safely falls back (`fallback_unavailable`) without disabling deterministic checks.
- **Targeted Tests (`41 passed`):** 11 unit, 8 integration/edge-case (empty DB, `404`, `409`, `413`, `422`, partial batch savepoint isolation), 7 invariant, 12 adversarial/SRE (NFKC/zero-width empty bypass, 12-thread race, DB outage `503`, LLM failure, 500-call batch), and 3 performance tests.

## 6. Empirical Benchmarks & Performance Metrics
Measured via `benchmarks/run_benchmark.py` (`Windows 11`, `Intel 12 physical / 16 logical cores`, `15.68 GB RAM`, Python `3.12.10`, `100,000` varied `2-12` turn synthetic calls, `seed=42`, Policy `v1.0.0`, `semantic_evaluator=disabled`):
- **Sequential (`1` worker):** `256.477 s` | `389.9 calls/s` | `mean=1.815 ms`, `p50=1.565 ms`, `p95=3.833 ms`, `p99=5.234 ms` | `0` errors | RSS `66.75 → 76.89 MB`.
- **Bounded Concurrent (`4` workers, max `8` chunks of `1,000` in flight):** `48.885 s` | `2,045.63 calls/s` (`5.25x` speedup) | `mean=1.261 ms`, `p50=1.158 ms`, `p95=2.241 ms`, `p99=2.693 ms` | `0` errors | `72.87 MB` RSS. Both modes yielded identical outcomes: `73,112 PASS`, `13,581 FLAG`, `13,307 BLOCK`.
- **DB Persistence (`2,000` calls, `batch_size=500`, local SQLite):** `81.377 s` | `24.58 calls/s` | `0` errors.

## 7. Trade-Off Analysis & Scalability Limits
- **Trade-Offs:** Synchronous HTTP + per-item savepoint isolation prioritizes strict audit completeness and batch fault isolation over raw bulk-insert speed; regex/invariant rules sacrifice semantic nuance for deterministic sub-2 ms audit guarantees.
- **10× Scale Bottlenecks & Remediation:** At 1M+ calls/day (~150+ peak calls/s), single-node SQLite/synchronous DB commits (`~25 calls/s` with per-item savepoints) and Python GIL in-process parsing become bottlenecks. Remediation: front ingestion with a bounded Kafka/Redis queue, scale stateless audit workers horizontally, switch to PostgreSQL batched `INSERT ... ON CONFLICT DO NOTHING` / `COPY` staging, and partition `audit_runs`/`call_turns` by `started_at`.

## 8. AI Assistance Audit Log (Mandatory)
- **Tools Used:** Antigravity Agentic Coding Assistant (Gemini 4 Hydrogen High).
- **Defects Diagnosed & Fixed:** (1) `@types/react-dom@^18.3.11` nonexistent version fixed to `^18.3.0`. (2) Out-of-bounds `guaranteed_kinds[idx]` in `synthetic.py` fixed via modulo indexing. (3) Redundant per-item `flush()`/`refresh()` in `ingestion.py` eliminated using pre-assigned UUID4s. (4) `"   \u200b  "` bypassed raw `strip()` in `TurnInput` and normalized to empty `PASS`; fixed via NFKC/invisible stripping before validation. (5) PowerShell UTF-16 LE BOM on `requirements.lock` fixed to UTF-8 LF for Docker compatibility (details in `AI_ASSISTANCE_LOG.md`).
