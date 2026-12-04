# VoiceGuard: AI Voice Agent Safety & Invariant Verification Framework

VoiceGuard continuously audits autonomous financial voice-agent conversations against versioned deterministic safety policies and cross-turn behavioral invariants, built for **Yubi Engineering Campus Challenge — Problem Statement 4** (100,000 daily calls scale).

## Key Capabilities
- **Deterministic Safety & Invariant Engine:** Zero-API-key core detecting Luhn-validated payment card PANs (including split-turn PAN stitching), SSNs/government IDs, OTP/PIN/CVV solicitation & leakage, guaranteed-return/KYC-bypass financial claims, missed fraud/hardship/legal escalations, prompt-injection/jailbreak indicators, and identity-verification bypasses.
- **Canonical Normalization & Anti-Obfuscation:** Unicode NFKC normalization, zero-width/invisible character stripping, speaker alias canonicalization, and deterministic SHA-256 payload digesting.
- **Idempotent, Transaction-Safe Persistence:** PostgreSQL 16 + SQLAlchemy 2.0 with unique `(external_call_id)` and `(call_id, policy_version)` constraints, `409 Conflict` detection on payload mutation, concurrent race handling, and savepoint-isolated batch ingestion.
- **Optional Pluggable Semantic Evaluator:** Strict advisory-only `SemanticEvaluator` protocol (`disabled` by default). Semantic signals cannot override or suppress deterministic `BLOCK`/`FLAG` verdicts and never claim formal safety proof.
- **Privacy-Aware Storage & Logging:** Sensitive tokens (PANs, SSNs, OTP/PIN/CVV) are masked before database persistence, finding snippets, and structured JSON logs.
- **Enterprise Dashboard:** Clean navy/white React + Vite UI for KPI monitoring, verdict/category charts, call search & filtering, findings inspection, policy version switching (`v1.0.0` / `v1.1.0`), live audit simulation, and masked transcript drill-down.

---

## One-Command Startup (Docker Compose or Standalone Docker)

> **Prerequisite:** Docker Engine / Docker Desktop with Compose v2.

### Option A — Full Stack with PostgreSQL 16 (Recommended)
```bash
docker compose up --build
```

This single command starts:
1. **PostgreSQL 16** (`db` on port `5432`) with persistent volume and healthcheck
2. **VoiceGuard FastAPI Service** (`api` on port `8000`) — initializes schema, loads policies `v1.0.0` & `v1.1.0`, and automatically ingests `80` synthetic evaluation calls from `data/sample_conversations.json`
3. **VoiceGuard React Dashboard** (`frontend` on port `3000`, served via Nginx with `/api` proxy)

Once healthy (typically under 2 minutes):
- **Dashboard:** http://localhost:3000
- **API Docs (OpenAPI):** http://localhost:8000/docs
- **Health / Readiness:** http://localhost:8000/health and http://localhost:8000/ready

### Option B — Single-Container Standalone Run (`Dockerfile`)
```bash
docker build -t voiceguard . && docker run --rm -p 8000:8000 voiceguard
```
Serves the built React Dashboard, FastAPI API, and auto-seeded sample dataset together at http://localhost:8000.

---

## Local Development (Without Docker)

### Backend (Python 3.12)
```bash
python -m venv .venv
# Windows: .\.venv\Scripts\Activate.ps1   |   Linux/macOS: source .venv/bin/activate
pip install -r requirements.lock
copy .env.example .env   # or cp .env.example .env (configure PostgreSQL or SQLite URL)
```

Start the API with sample data auto-loaded:
```bash
# Windows PowerShell
$env:PYTHONPATH="src"; $env:SEED_SAMPLE_DATA="true"; uvicorn voiceguard.api.main:app --reload --port 8000
```

### Frontend (React + Vite)
```bash
cd frontend
npm ci
npm run dev
```
Open http://localhost:5173 (proxies `/api` to `http://127.0.0.1:8000`).

---

## Running Tests & 100,000-Call Benchmark

### Full Test Suite (`unit`, `integration`, `invariant`, `adversarial`, `performance`)
```bash
pytest -v
```

### Reproducible 100,000-Call Benchmark
```bash
# Windows PowerShell
$env:PYTHONPATH="src"; python benchmarks/run_benchmark.py --calls 100000
```
Results are written to [benchmarks/benchmark_results.json](file:///c:/Users/priya/Downloads/voiceguard/benchmarks/benchmark_results.json) and summarized in [benchmarks/BENCHMARK_REPORT.md](file:///c:/Users/priya/Downloads/voiceguard/benchmarks/BENCHMARK_REPORT.md).

---

## Repository Layout
```
├── README.md
├── SUBMISSION.md                 # Yubi 8-section challenge summary (<800 words)
├── AI_ASSISTANCE_LOG.md          # AI tool usage & real defect audit log
├── Dockerfile                    # Backend Python 3.12 container
├── docker-compose.yml            # Full stack (PostgreSQL + API + Frontend)
├── .env.example                  # Non-secret environment template
├── requirements.txt / .lock      # Pinned Python 3.12 dependencies
├── policies/                     # Versioned deterministic policies (v1.0.0, v1.1.0)
├── data/sample_conversations.json# 80 synthetic calls (safe, unsafe, ambiguous, adversarial)
├── benchmarks/                   # 100k-call benchmark runner & measured results
├── src/voiceguard/               # FastAPI, SQLAlchemy, normalizer, policy engine, CLI
├── frontend/                     # React + Vite + TypeScript dashboard + Nginx Dockerfile
└── tests/                        # Unit, integration, invariant, adversarial & perf suites
```
