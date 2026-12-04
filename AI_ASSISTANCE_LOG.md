# AI Assistance Audit Log

## 1. AI Tools Used
- **Antigravity Agentic Coding Assistant (Gemini 4 Hydrogen High)** — Used for architecture scaffolding, Python 3.12 / FastAPI / SQLAlchemy / React implementation, test authoring, and verification execution.

## 2. Real Defects & Flawed Assumptions Discovered and Corrected

### Incident 1 — Nonexistent npm Type Package Version (`frontend/package.json`)
- **Discovery:** Running `npm install` in `frontend/` failed with `ETARGET: No matching version found for @types/react-dom@^18.3.11`.
- **Root Cause:** The initially generated `package.json` assumed `@types/react-dom` mirrored `@types/react`'s patch versioning (`18.3.11+`), which does not exist in the npm registry.
- **Correction:** Pinned `@types/react-dom` to `^18.3.0`, re-ran `npm install` (generating `frontend/package-lock.json`), and verified clean compilation with `tsc -b && vite build`.

### Incident 2 — Out-of-Bounds Index in Synthetic Data Generator (`src/voiceguard/services/synthetic.py`)
- **Discovery:** Code inspection of `generate_synthetic_dataset()` before running the CLI seeder revealed `guaranteed_kinds[idx]` inside `if idx < 24`, whereas `len(guaranteed_kinds) == 8`, which would raise `IndexError` at `idx == 8`.
- **Root Cause:** Redundant conditional branches introduced an unguarded direct index instead of modulo indexing.
- **Correction:** Simplified to `kind = guaranteed_kinds[idx % len(guaranteed_kinds)] if idx < 24 else None` and verified `python -m voiceguard.cli seed --count 80 --file-only` produced all 80 balanced conversations without error.

### Incident 3 — Excessive Round-Trips in Batch Ingestion (`src/voiceguard/services/ingestion.py`)
- **Discovery:** Running the initial 10,000-call database persistence benchmark yielded `36.33 calls/sec` due to 3 separate `db.flush()` calls plus `db.refresh(audit_row)` and lazy-loading `audit_row.findings` for every call inside savepoints.
- **Root Cause:** Relied on post-flush DB-generated UUID defaults and ORM relationship refresh instead of pre-assigning UUIDs in memory.
- **Correction:** Assigned deterministic UUID4 strings in Python for `CallModel`, `CallTurnModel`, `AuditRunModel`, and `AuditFindingModel`, used `db.add_all()`, and built the `SingleIngestResponse` directly from `eval_out`, improving `pytest` runtime from `25.02s` to `12.13s` and increasing SQLite persistence throughput from `36.33` to `40.07 calls/sec` while keeping savepoint isolation intact.

### Incident 4 — Invisible-Character Empty Transcript Bypass (`src/voiceguard/schemas/conversation.py`)
- **Discovery:** Adversarial SRE testing (`test_sre_3_4_6_missing_info_empty_transcripts_and_malformed_json`) submitted `text: "   \u200b  "`, which passed `TurnInput.validate_text_non_blank` (`value.strip()` was non-empty) and subsequently became an empty string after `normalize_text()` stripped `\u200b`, returning HTTP `201 PASS`.
- **Root Cause:** Input validation used raw `str.strip()` instead of stripping NFKC/invisible/control characters prior to the non-empty check.
- **Correction:** Updated `TurnInput.validate_text_non_blank` to normalize NFKC and strip invisible/control characters before checking emptiness, returning HTTP `422`.

### Incident 5 — UTF-16 LE Encoding on Pinned Requirements Files (`requirements.lock`, `requirements.txt`)
- **Discovery:** Evaluation audit via `git log --stat` flagged `requirements.lock` and `requirements.txt` as binary (`Bin 0 -> 1128 bytes`), caused by PowerShell 5.1 `>` redirection writing UTF-16 LE with BOM, which breaks `pip install -r` on Linux/Docker.
- **Root Cause:** Used PowerShell shell redirection for `pip freeze` instead of UTF-8 file output.
- **Correction:** Rewrote both `requirements.lock` and `requirements.txt` in UTF-8 without BOM (`LF` line endings) using Python.
