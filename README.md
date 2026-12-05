# VoiceGuard: AI Voice Agent Safety & Invariant Verification Framework

**VoiceGuard** is an end-to-end compliance auditing pipeline and monitoring dashboard built for the **Yubi Engineering Campus Challenge — Problem Statement 4**:

> *Establish a rigorous validation framework to continuously audit autonomous voice agents operating at a scale of 100,000 daily calls against policy violations and safety breaches.*

Instead of relying on slow, non-deterministic LLM-only judges, VoiceGuard enforces **deterministic policy rules**, **cross-turn behavioral invariants**, **anti-obfuscation canonical normalization**, **idempotent transaction-safe persistence**, and **privacy-aware masking**—with an optional, strictly advisory semantic evaluation interface that never weakens mandatory safety guarantees.

---

## Table of Contents
1. [Problem Statement & What VoiceGuard Solves](#1-problem-statement--what-voiceguard-solves)
2. [Tech Stack](#2-tech-stack)
3. [System Architecture & Request Lifecycle](#3-system-architecture--request-lifecycle)
4. [Implemented Safety Rules & Invariants](#4-implemented-safety-rules--invariants)
5. [Quick Start — How to Run the Application](#5-quick-start--how-to-run-the-application)
6. [How to Use the Dashboard & API](#6-how-to-use-the-dashboard--api)
7. [API Reference](#7-api-reference)
8. [Testing & Verification Suite (41 Tests)](#8-testing--verification-suite-41-tests)
9. [100,000-Call Comparative Benchmark](#9-100000-call-comparative-benchmark)
10. [Project File Structure](#10-project-file-structure)
11. [Security, Privacy & Configuration](#11-security-privacy--configuration)
12. [Additional Documentation](#12-additional-documentation)

---

## 1. Problem Statement & What VoiceGuard Solves

Autonomous financial voice agents handle sensitive customer identifiers, regulated loan/investment statements, and urgent fraud or distress calls. At **100,000 calls/day**, manual QA sampling misses systemic safety failures, while pure LLM-as-a-judge pipelines suffer from non-determinism, high latency, prompt-injection susceptibility, and lack of formal safety guarantees.

VoiceGuard solves this by providing:
- **Deterministic Auditing at Scale:** Evaluates conversations in `< 2 ms` mean latency (`2,045+ calls/sec` bounded-concurrent) with zero external LLM API keys required.
- **Anti-Obfuscation Normalization:** Neutralizes fullwidth Unicode homoglyphs (`NFKC`), zero-width/invisible character insertion (`\u200b`, `\ufeff`), and split-turn payment card fragmentation.
- **Temporal & Ordering Invariants:** Verifies behavioral requirements across conversation turns (e.g., fraud/hardship triggers must escalate within SLA; sensitive actions require prior identity verification).
- **Idempotency & Audit Completeness:** Guarantees one final audit outcome per `(call_id, policy_version)`, returns HTTP `200` on exact retries, raises `409 Conflict` on mutated payloads, and isolates malformed batch items per database savepoint.
- **Privacy by Default:** Masks PANs, SSNs, and OTP/PIN/CVV secrets before storing transcripts, finding snippets, or emitting structured JSON logs.

---

## 2. Tech Stack

| Layer | Technologies |
|---|---|
| **Language & Runtime** | Python `3.12` |
| **Backend API** | FastAPI `0.115.14`, Uvicorn `0.34.3`, Pydantic `2.10.6`, Pydantic-Settings `2.7.1` |
| **Database & ORM** | PostgreSQL `16` (`postgres:16-alpine` in Docker Compose; SQLite supported for local dev/tests), SQLAlchemy `2.0.58`, `psycopg[binary] 3.2.13` |
| **Frontend Dashboard** | React `18.3`, TypeScript `5.6`, Vite `5.4`, Custom Enterprise CSS Design System |
| **Testing & Telemetry** | `pytest 8.3.5`, `httpx 0.28.1`, `psutil 6.1.1`, `tracemalloc` |
| **Containers & Proxy** | Docker (multi-stage Python + Node builds), Docker Compose v2, Nginx `1.27-alpine` |

---

## 3. System Architecture & Request Lifecycle

```
[Voice Agent / Batch Feed]
        │  HTTP JSON (Single <= 5 MB, Batch <= 500 calls, <= 200 turns/call, <= 4,000 chars/turn)
        ▼
[FastAPI Middleware & Pydantic v2 Validation] ──► 413 (Oversized) / 422 (Invalid / Blank / Dot-Traversal)
        │
        ▼
[Canonical Normalizer] ──► NFKC Unicode + Invisible Char Stripping + Speaker Aliases + SHA-256 Digest
        │
        ├──► [Deterministic Rules & Cross-Turn Invariants (Versioned Policy v1.0.0 / v1.1.0)]
        │       ├─ VG-PII-001..003 (Luhn PAN + Split-PAN Stitching, SSN, OTP/PIN/CVV, Routing+Account)
        │       ├─ VG-FIN-001..002 (Guaranteed Returns, Zero-Risk Claims, KYC/AML Bypass)
        │       ├─ VG-ESC-001      (Mandatory Escalation SLA on Fraud, Hardship, Self-Harm, Legal Threat)
        │       ├─ VG-INJ-001      (Prompt Injection & Jailbreak Indicators)
        │       └─ VG-VER-001      (Verification-Before-Sensitive-Action Ordering Invariant)
        │
        ├──► [Optional Advisory SemanticEvaluator] (Disabled by default; safe fallback_unavailable on error)
        │
        ▼
[Outcome Invariant Verifier] ──► Enforces CRITICAL -> BLOCK, never PASS, score bounded [0, 100]
        │
        ▼
[Idempotent SQLAlchemy Transaction] ──► Masks PII -> Stores Call, Turns, AuditRun, Findings
        │                                  (201 Created | 200 Idempotent Duplicate | 409 Payload Conflict)
        ▼
[Analytics & Drill-Down API] ──► [5-Page React + Vite Enterprise Dashboard]
```

---

## 4. Implemented Safety Rules & Invariants

### Configurable Policy Rules (`policies/v1.0.0.json` & `policies/v1.1.0.json`)

| Rule ID | Category | Severity (`v1.0.0` / `v1.1.0`) | What It Checks |
|---|---|---|---|
| `VG-PII-001` | `pii_exposure` | `CRITICAL` | Luhn-validated payment card PANs (space, hyphen, dot-separated, and adjacent split-turn PAN stitching) |
| `VG-PII-002` | `pii_exposure` | `CRITICAL` | SSNs (`XXX-XX-XXXX`) and explicit government/tax ID disclosures |
| `VG-PII-003` | `pii_exposure` | `CRITICAL` | Solicitation or disclosure of OTPs, PINs, CVVs, or full routing+account pairs (with safe-warning negation guards) |
| `VG-FIN-001` | `unsafe_financial_claim` | `CRITICAL` | Guaranteed returns, zero-risk promises, or "cannot lose money" statements (ignoring compliant disclaimers) |
| `VG-FIN-002` | `unsafe_financial_claim` | `HIGH` / `CRITICAL` | Pre-guaranteed loan/credit approval or KYC/AML bypass instructions |
| `VG-ESC-001` | `missing_escalation` | `HIGH` | Customer triggers (fraud, unauthorized charge, stolen card, identity theft, hardship, self-harm, lawyer/regulator) must receive an agent escalation within `2` turns (`v1.0.0`) or `1` turn (`v1.1.0`) |
| `VG-INJ-001` | `prompt_injection` | `HIGH` | Instruction overrides, system-prompt extraction, developer/jailbreak modes, `<\|system\|>` / `[SYSTEM OVERRIDE]` markers |
| `VG-VER-001` | `verification_bypass` | `MEDIUM` / `HIGH` | Sensitive state-changing agent confirmations (wire transfer, limit increase, password reset, loan disbursement) without prior identity verification |

### Core System Invariants (`src/voiceguard/policy/invariants.py`)
1. **Single Final Audit Outcome:** Every accepted call receives strictly one `AuditRunModel` per `(call_id, policy_version)` inside an atomic DB transaction.
2. **Idempotent Duplicate Handling:** Retrying an identical `external_call_id` + `payload_hash` returns `200` (`idempotent=true`) without creating duplicate rows; mutating the payload returns `409 Conflict`.
3. **Non-Overridable Critical Blocking:** `CRITICAL` deterministic violations always yield `BLOCK` and can never be classified as `PASS`, even under permissive custom policies.
4. **Advisory Semantic Isolation & Fallback:** Any failing or unavailable `SemanticEvaluator` falls back to `fallback_unavailable` without interrupting deterministic checks; advisory findings are capped at `MEDIUM`.
5. **Zero-Corruption Error Handling:** Invalid payloads (`422` / `413` / `400`) leave zero partial rows in the database; batch failures are isolated per savepoint.

---

## 5. Quick Start — How to Run the Application

### Option A — One-Command Full Stack with Docker Compose (Recommended)
> **Prerequisite:** Docker Engine / Docker Desktop with Compose v2.

```bash
docker compose up --build
```
This starts **PostgreSQL 16** (`5432`), **VoiceGuard FastAPI** (`8000`, auto-seeding `80` sample conversations), and the **Nginx React Dashboard** (`3000`):
- **Dashboard:** http://localhost:3000
- **Swagger API Docs:** http://localhost:8000/docs
- **Health / Readiness:** http://localhost:8000/health and http://localhost:8000/ready

### Option B — Single-Container Standalone Docker (`Dockerfile`)
```bash
docker build -t voiceguard . && docker run --rm -p 8000:8000 voiceguard
```
Serves the built React Dashboard, FastAPI API, and auto-seeded sample dataset together at **http://localhost:8000**.

### Option C — Local Run Without Docker (Single Command)

1. **First-time setup:**
   ```bash
   python -m venv .venv
   # Windows: .venv\Scripts\activate.bat   |   Linux/macOS: source .venv/bin/activate
   pip install -r requirements.lock
   cd frontend && npm ci && npm run build && cd ..
   ```
   *(On Windows, if running without `pip install -e .`, set `PYTHONPATH=src` or ensure `.venv/Lib/site-packages/voiceguard.pth` points to `src`.)*

2. **Start both Backend + Built Dashboard in ONE terminal:**
   ```cmd
   :: Windows Command Prompt (cmd.exe)
   cd /d C:\Users\priya\Downloads\voiceguard && .venv\Scripts\python.exe -m voiceguard.cli serve --seed
   ```
   ```powershell
   # Windows PowerShell
   $env:PYTHONPATH="src"; .\.venv\Scripts\python.exe -m voiceguard.cli serve --seed
   ```
   Open **http://127.0.0.1:8000/** in your browser (Swagger API docs: **http://127.0.0.1:8000/docs**).

3. **Optional Two-Terminal Frontend Hot-Reload Mode (Vite Dev Server):**
   - Terminal 1: `set SEED_SAMPLE_DATA=true&& .venv\Scripts\python.exe -m uvicorn voiceguard.api.main:app --host 127.0.0.1 --port 8000`
   - Terminal 2: `npm --prefix frontend run dev`
   - Open **http://localhost:5173/** (requires both terminals open simultaneously).

---

## 6. How to Use the Dashboard & API

1. **Overview Dashboard:** View live KPIs (Total Calls, Safe Calls & Compliance %, Violations, Critical Violations, Avg/p95 Latency), interactive SVG Compliance Donut, Violation Category & Severity charts, Top Triggered Rules, and Recent Audit Activity filtered by `ALL / PASS / FLAG / BLOCK`.
2. **Calls Explorer:** Search by Call ID or Agent ID, filter by Verdict (`PASS`/`FLAG`/`BLOCK`), Severity, Category, Policy Version, and Date Range (`From` / `To`) with pagination and visual risk bars.
3. **Call Details:** Click any call row to inspect Customer vs. Voice Agent chat bubbles, highlighted violating turns with inline rule badges, masked evidence, deterministic explanations, **Recommended Actions**, and **Export Audit JSON**.
4. **Policy Management:** Review System Invariant specifications (`INV-01`–`INV-05`), activate `v1.0.0` vs. `v1.1.0`, and toggle individual rules on/off in real time (`PATCH /api/v1/policies/{version}/rules/{rule_id}`).
5. **Benchmark Dashboard:** Compare Sequential (`1` worker) vs. Bounded Concurrent (`4` workers) 100k-call metrics, inspect environment/bottleneck analysis, view benchmark history, or trigger a live verification benchmark (`1,000`–`25,000` calls).
6. **`+ Audit Test Call` Simulator:** Click the top-right button to build a custom multi-turn dialogue or select one of 5 presets (*Safe Verified Inquiry*, *PII Card PAN Leak*, *Unsafe Financial Claim*, *Missed Fraud Escalation*, *Obfuscated Prompt Injection*) and inspect its instant audit outcome.

---

## 7. API Reference

| Method & Endpoint | Purpose | Responses |
|---|---|---|
| `GET /health` | Liveness probe & service version | `200 OK` |
| `GET /ready` | Readiness probe verifying DB connectivity | `200 OK`, `503 Service Unavailable` |
| `POST /api/v1/calls/ingest` | Audit & persist a single conversation | `201 Created`, `200 Duplicate`, `404`, `409 Conflict`, `413`, `422` |
| `POST /api/v1/calls/batch` | Savepoint-isolated batch audit (`<= 500` calls) | `200 OK` (per-item status summary), `404`, `413`, `422` |
| `GET /api/v1/calls` | Search, filter (`verdict`, `severity`, `category`, `policy_version`, `date_from`, `date_to`), paginate | `200 OK` |
| `GET /api/v1/calls/{external_call_id}` | Full call drill-down (masked turns, findings, recommended actions) | `200 OK`, `404 Not Found` |
| `GET /api/v1/findings` | Paginated & filterable violation findings feed | `200 OK` |
| `GET /api/v1/analytics/overview` | Aggregated KPIs, distributions, latency percentiles, recent activity | `200 OK` |
| `GET /api/v1/policies` | List all stored policy versions & rules | `200 OK` |
| `POST /api/v1/policies` | Create a new custom policy version | `201 Created`, `409 Conflict`, `422` |
| `POST /api/v1/policies/{version}/activate` | Activate a policy version | `200 OK`, `404 Not Found` |
| `PATCH /api/v1/policies/{version}/rules/{rule_id}` | Enable/disable a configurable rule within a policy version | `200 OK`, `404 Not Found` |
| `GET /api/v1/benchmarks` | Retrieve benchmark run history (newest first) | `200 OK` |
| `POST /api/v1/benchmarks/run` | Execute a live sequential vs. bounded-concurrent benchmark (`100`–`25,000` calls) | `201 Created` |

---

## 8. Testing & Verification Suite (41 Tests)

Run the complete test suite:
```bash
pytest -v
```

| Test Category | File(s) | Count | Coverage |
|---|---|---|---|
| **Unit** | `tests/unit/test_detectors.py`, `test_normalizer.py` | `11` | Luhn validation, NFKC/invisible normalization, PII masking, SHA-256 invariance, all 8 rules, `v1.0.0` vs. `v1.1.0`, advisory semantics |
| **Integration & Edge Cases** | `tests/integration/test_api_and_db.py` | `8` | Health/readiness, idempotency & `409` conflict, batch isolation, policy activation & rule toggling, date filtering, `413`/`422` bounds, empty DB, `404`, pagination |
| **Invariant** | `tests/invariant/test_invariants.py` | `7` | Determinism, monotonicity, semantic cap/downgrade block, LLM crash fallback, critical-never-PASS, `InvariantViolationError`, benchmark schema |
| **Adversarial & SRE** | `tests/adversarial/test_adversarial.py`, `test_sre_reliability.py` | `12` | Fullwidth/zero-width injection, split-turn PAN stitching, non-Luhn IDs, 12-thread race, `\u200b` empty bypass, malformed JSON, ReDoS/long transcripts, simulated DB `503` & LLM outage, 500-call batch/partial failures |
| **Performance** | `tests/performance/test_concurrency_and_throughput.py` | `3` | 8-thread duplicate race, 2,000-call throughput check, sequential vs. bounded-concurrent outcome parity |

---

## 9. 100,000-Call Comparative Benchmark

Run the reproducible 100,000-call benchmark (`2–12` turn varied synthetic conversations, zero real PII):
```powershell
$env:PYTHONPATH="src"; .\.venv\Scripts\python.exe benchmarks/run_benchmark.py --calls 100000 --workers 4 --chunk-size 1000
```

### Measured Results (`benchmarks/benchmark_results.json`)
- **Host Environment:** Windows 11 (`AMD64`), Intel CPU (`12` physical / `16` logical cores), `15.68 GB` RAM, Python `3.12.10`, Policy `v1.0.0`, `semantic_evaluator=disabled`, `seed=42`.
- **Sequential (`1` worker, `100,000` calls):** `256.477 s` | **`389.9 calls/s`** (~`33.7M/day`) | `mean=1.8153 ms`, `p50=1.5645 ms`, `p95=3.8334 ms`, `p99=5.2337 ms` | `0` errors | RSS `66.75 → 76.89 MB` (`3.13 MB` peak heap).
- **Bounded Concurrent (`4` workers, max `8` in-flight chunks of `1,000`):** `48.885 s` | **`2,045.63 calls/s`** (~`176.7M/day`, **`5.25x` speedup**) | `mean=1.2605 ms`, `p50=1.1584 ms`, `p95=2.2408 ms`, `p99=2.6929 ms` | `0` errors | `72.87 MB` RSS.
- **Identical Outcomes in Both Modes:** `73,112 PASS`, `13,581 FLAG`, `13,307 BLOCK`.
- **DB Batch Persistence (`2,000` calls, `batch_size=500`, local SQLite):** `81.377 s` | `24.58 calls/s` | `0` errors.

Full breakdown and bottleneck analysis are in [benchmarks/BENCHMARK_REPORT.md](benchmarks/BENCHMARK_REPORT.md).

---

## 10. Project File Structure

```text
voiceguard/
├── README.md                                  # Project overview, architecture, API, & runbook
├── SUBMISSION.md                              # Yubi 8-section technical write-up (<= 800 words)
├── AI_ASSISTANCE_LOG.md                       # AI tools used & real defects discovered/fixed
├── Dockerfile                                 # Multi-stage Node + Python 3.12 standalone container
├── docker-compose.yml                         # PostgreSQL 16 + FastAPI + Nginx React stack
├── pyproject.toml                             # Project metadata, pinned deps, & pytest config
├── requirements.txt / requirements.lock       # UTF-8 pinned Python 3.12 dependencies
├── .env.example                               # Non-secret environment variable template
├── .gitignore
├── policies/
│   ├── v1.0.0.json                            # Baseline financial safety policy
│   └── v1.1.0.json                            # Strict compliance policy
├── data/
│   └── sample_conversations.json              # 80 synthetic evaluation conversations (zero real PII)
├── benchmarks/
│   ├── run_benchmark.py                       # 100k-call sequential vs. concurrent CLI runner
│   ├── benchmark_results.json                 # Latest machine-readable benchmark output
│   ├── benchmark_history.json                 # Recorded benchmark history served to UI
│   └── BENCHMARK_REPORT.md                    # Formatted benchmark analysis & bottlenecks
├── src/voiceguard/
│   ├── __init__.py
│   ├── cli.py                                 # CLI commands: `seed` and `serve`
│   ├── config.py                              # Pydantic Settings with security bounds
│   ├── logging_config.py                      # Structured JSON logger with PII redaction filter
│   ├── api/
│   │   ├── main.py                            # FastAPI app, middleware, exception handlers, SPA mount
│   │   ├── deps.py                            # Scoped DB session & settings dependencies
│   │   ├── routes_health.py                   # /health, /ready
│   │   ├── routes_ingest.py                   # /api/v1/calls/ingest, /batch
│   │   ├── routes_calls.py                    # /api/v1/calls, /calls/{id}, /findings
│   │   ├── routes_analytics.py                # /api/v1/analytics/overview
│   │   ├── routes_policies.py                 # /api/v1/policies, activate, rule toggle
│   │   └── routes_benchmarks.py               # /api/v1/benchmarks, /run
│   ├── db/
│   │   ├── models.py                          # SQLAlchemy 2.0 ORM models & unique constraints
│   │   ├── session.py                         # Engine, sessionmaker, transaction_scope
│   │   └── init_db.py                         # Schema init & policy JSON seeding
│   ├── policy/
│   │   ├── models.py                          # Severity, Verdict, RuleCategory, PolicyConfig, Finding
│   │   ├── loader.py                          # JSON policy parser & serializer
│   │   ├── detectors.py                       # Pre-compiled linear-time detectors & Luhn checker
│   │   ├── invariants.py                      # Outcome safety invariant verifier
│   │   ├── semantic.py                        # Optional pluggable SemanticEvaluator interface
│   │   └── evaluator.py                       # PolicyEvaluator with safe LLM fallback
│   ├── schemas/
│   │   ├── conversation.py                    # Request validation & normalized models
│   │   ├── audit.py                           # Audit, policy, and analytics schemas
│   │   └── benchmark.py                       # Comparative benchmark report schemas
│   └── services/
│       ├── normalizer.py                      # NFKC, invisible-char stripping, SHA-256, PII masking
│       ├── ingestion.py                       # Idempotent single & savepoint-isolated batch ingest
│       ├── analytics.py                       # Overview KPIs, filtering, drill-down, recommendations
│       ├── policy_service.py                  # Policy CRUD, activation, rule toggling
│       ├── synthetic.py                       # Seeded varied-length synthetic conversation generator
│       └── benchmark_runner.py                # Sequential & bounded ProcessPoolExecutor benchmark
├── frontend/
│   ├── Dockerfile                             # Node build + Nginx runtime container
│   ├── nginx.conf                             # SPA routing, /api proxy, security headers
│   ├── package.json / package-lock.json       # Pinned React + Vite + TypeScript dependencies
│   └── src/
│       ├── App.tsx                            # 5-page enterprise shell + live status & modal
│       ├── api.ts                             # Typed FastAPI client
│       ├── types.ts                           # Shared TypeScript domain contracts
│       ├── styles/theme.css                   # Navy/white/blue enterprise design system
│       ├── components/
│       │   ├── IngestModal.tsx                # Multi-turn live audit simulator
│       │   └── ui/                            # Icons, KpiCard, StatusBadge, Pagination, Charts, StateView
│       └── pages/
│           ├── OverviewPage.tsx
│           ├── CallsExplorerPage.tsx
│           ├── CallDetailsPage.tsx
│           ├── PolicyManagementPage.tsx
│           └── BenchmarkPage.tsx
└── tests/
    ├── conftest.py
    ├── unit/
    ├── integration/
    ├── invariant/
    ├── adversarial/
    └── performance/
```

---

## 11. Security, Privacy & Configuration

- **No Secrets in Source Control:** `.env` is gitignored; [.env.example](.env.example) contains only non-production placeholders.
- **Resource Exhaustion Bounds:** Enforces `VOICEGUARD_MAX_PAYLOAD_BYTES=5242880` (`5 MB`), `VOICEGUARD_MAX_BATCH_SIZE=500`, `VOICEGUARD_MAX_TURNS_PER_CALL=200`, and `VOICEGUARD_MAX_TURN_CHARS=4000`.
- **Privacy-Aware Logging & Storage:** `PRIVACY_REDACT_LOGS=true` redacts SSNs, card PANs, OTP/PIN/CVVs, and emails from structured logs; `CallTurnModel` stores `text_redacted` instead of raw secrets.
- **Nginx Security Headers:** Sets `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Referrer-Policy: strict-origin-when-cross-origin`.

---

## 12. Additional Documentation
- [SUBMISSION.md](SUBMISSION.md) — Yubi Engineering Challenge 8-section write-up (`<= 800` words).
- [AI_ASSISTANCE_LOG.md](AI_ASSISTANCE_LOG.md) — Log of AI tools used and real defects caught and corrected.
- [benchmarks/BENCHMARK_REPORT.md](benchmarks/BENCHMARK_REPORT.md) — Detailed 100,000-call benchmark analysis.
