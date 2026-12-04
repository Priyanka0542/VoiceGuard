# VoiceGuard — Yubi Engineering Challenge Submission (Problem Statement 4)

## 1. Candidate & Submission Metadata
- **Candidate Name:** `<CANDIDATE_NAME>`
- **Institution / Roll ID:** `<INSTITUTION_AND_ID>`
- **Email:** `<CANDIDATE_EMAIL>`
- **Problem Statement:** Problem Statement 4 — AI Voice Agent Safety & Invariant Verification Framework
- **Repository Commit Hash:** `<COMMIT_HASH>`

## 2. Problem Understanding & Scope
Autonomous financial voice agents handle sensitive personal data, regulated credit/investment statements, and high-trust customer distress scenarios. At 100,000 daily calls, manual QA misses systemic failures and LLM-only judges introduce non-determinism, latency, and unverified safety claims. VoiceGuard audits conversations continuously using deterministic rule and cross-turn invariant verification, backed by idempotent persistence, versioned policies, and an enterprise compliance dashboard.

## 3. System Architecture & Design Decisions
VoiceGuard separates stateless deterministic auditing from relational persistence and visualization:
- **Ingestion & Validation:** FastAPI (`/api/v1/calls/ingest`, `/batch`) enforces strict payload size (`5 MB`), batch (`500`), turn (`200`), and character (`4,000`) bounds via Pydantic v2 and HTTP middleware.
- **Canonical Normalization:** Normalizes text via Unicode NFKC, strips zero-width/invisible obfuscation characters, canonicalizes speaker aliases (`user`/`assistant` → `customer`/`agent`), and computes a deterministic SHA-256 payload digest.
- **Policy Engine:** Evaluates versioned JSON policies (`v1.0.0`, `v1.1.0`) covering Luhn-verified payment card PANs (including split-turn stitching), SSNs/government IDs, OTP/PIN/CVV exposure, guaranteed-return/KYC-bypass claims, missed fraud/hardship/legal escalations, prompt-injection indicators, and unverified sensitive actions.
- **Storage & Frontend:** PostgreSQL 16 (SQLAlchemy 2.0) persists redacted transcripts, audit runs, and findings; a React + Vite dashboard provides KPI charts, multi-filter search, policy switching, live call testing, and transcript drill-down.

## 4. Safety Invariants & AI Evaluation Boundary
VoiceGuard enforces strict architectural invariants verified by automated tests:
1. **Determinism:** Identical normalized calls under the same policy always yield identical verdicts, severities, risk scores, and findings.
2. **Monotonicity:** Appending violating turns never reduces risk score or severity.
3. **Advisory Semantic Boundary:** The pluggable `SemanticEvaluator` (`disabled` by default; no LLM API key required) cannot suppress deterministic findings or downgrade a `BLOCK`/`FLAG` verdict, and its severity is capped at `MEDIUM`. VoiceGuard never claims an LLM has proved safety.

## 5. Data Model, Idempotency & Privacy Controls
- **Idempotency & Concurrency:** Unique constraints on `calls.external_call_id`, `call_turns(call_id, turn_index)`, `call_turns(call_id, event_id)`, and `audit_runs(call_id, policy_version)` prevent duplicate audits. Exact retries return HTTP `200` (`idempotent=true`); mutated payloads for an existing `external_call_id` return `409 Conflict`. Concurrent race submissions are resolved via `IntegrityError` rollback and re-fetch. Batch ingestion isolates malformed or conflicting items per savepoint.
- **Privacy by Default:** Raw PANs, SSNs, and OTP/PIN/CVV codes are masked before database storage, finding snippets, and structured JSON log output. No secrets exist in source control.

## 6. Verification & Adversarial Testing
The `pytest` suite (`41` tests, all passing) covers:
- **Unit (`11`):** Luhn checks, normalizer masking/hashing, all 8 rule families, policy version differences (`FLAG` in `v1.0.0` vs `BLOCK` in `v1.1.0`), and advisory semantic behavior.
- **Integration (`8`):** Health/readiness, idempotent retry vs `409` conflict, batch error isolation, policy activation/rule toggling, date filtering, `413`/`422` payload bounds, zero-corruption validation errors, and empty/pagination/404 edge cases.
- **Invariant (`7`):** Repeated-run determinism, monotonicity, semantic downgrade prevention, unavailable LLM fallback, non-overridable critical-violation blocking, invariant verifier guards, and benchmark schema validation.
- **Adversarial (`12`):** NFKC/zero-width obfuscation, split-turn PAN stitching, non-Luhn IDs, plus 8 SRE reliability tests (12-thread duplicate race, blank/invisible transcripts, malformed JSON, ReDoS/long transcripts, unknown policies, simulated DB outage, LLM outage, and 500-call batch/partial failures).
- **Performance (`3`):** 8-thread concurrent duplicate race, 2,000-call throughput check, and sequential vs. bounded-concurrent determinism.

## 7. Measured Benchmark Results (100,000 Synthetic Calls)
Executed via `benchmarks/run_benchmark.py` (`Windows 11`, `12` physical / `16` logical CPUs, `15.68 GB` RAM, Python `3.12.10`, `2-12` turn varied transcripts):
- **Sequential (`1` worker):** `256.477 s` | `389.9 calls/sec` | `mean=1.815 ms`, `p50=1.565 ms`, `p95=3.833 ms`, `p99=5.234 ms` | `0` errors | RSS `66.75 → 76.89 MB` (`3.13 MB` peak heap).
- **Bounded Concurrent (`4` workers, max `8` chunks of `1,000` in flight):** `48.885 s` | `2,045.63 calls/sec` (`5.25x` speedup) | `mean=1.261 ms`, `p50=1.158 ms`, `p95=2.241 ms`, `p99=2.693 ms` | `0` errors | `72.87 MB` RSS. Both modes yielded identical outcomes: `73,112 PASS`, `13,581 FLAG`, `13,307 BLOCK`.
- **Database Batch Persistence (`2,000` calls, `batch_size=500`, local SQLite):** `81.377 s` | `24.58 calls/sec` | `0` errors.

## 8. Limitations, Environment Notes & AI Assistance
- **Docker Verification Note:** Docker Engine was not installed on the build host, so `Dockerfile` and `docker-compose.yml` were authored and reviewed statically rather than executed via `docker compose up` locally; all backend, frontend, benchmark, and `pytest` checks were verified directly on the host.
- **Scope Limits:** Regex/invariant rules assume English transcripts and do not model external CRM/telephony audio metadata.
- **AI Assistance Audit:** Detailed in `AI_ASSISTANCE_LOG.md`, including real defects caught during build/inspection (`@types/react-dom` nonexistent version pin, `guaranteed_kinds` indexing bug, and redundant per-item DB flushes in `ingest_batch`).
