"""CLI entrypoint for seeding sample data, running the 100k benchmark, and serving API."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

import uvicorn

from voiceguard.config import get_settings
from voiceguard.db.init_db import ensure_policies_seeded, init_schema
from voiceguard.db.session import create_db_engine, create_session_factory
from voiceguard.schemas.conversation import BatchIngestRequest
from voiceguard.services.ingestion import ingest_batch
from voiceguard.services.synthetic import generate_synthetic_dataset, write_sample_dataset


def cmd_seed(count: int, write_file_only: bool) -> None:
    sample_path = Path("data/sample_conversations.json")
    written = write_sample_dataset(sample_path, count=count, seed=42)
    print(f"Wrote {written} synthetic conversations to {sample_path}")
    if write_file_only:
        return

    settings = get_settings()
    engine = create_db_engine(settings.database_url)
    init_schema(engine)
    session_factory = create_session_factory(engine)
    with session_factory() as db:
        ensure_policies_seeded(db, settings)
        with sample_path.open("r", encoding="utf-8") as fh:
            calls = json.load(fh)
        res = ingest_batch(db, BatchIngestRequest(calls=calls), settings)
        print(
            f"Ingested sample data into DB: created={res.created}, "
            f"duplicates={res.duplicates}, conflicts={res.conflicts}, errors={res.errors}"
        )


def main() -> None:
    parser = argparse.ArgumentParser(prog="voiceguard", description="VoiceGuard CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    seed_p = sub.add_parser("seed", help="Generate and load synthetic sample conversations")
    seed_p.add_argument("--count", type=int, default=80)
    seed_p.add_argument("--file-only", action="store_true")

    serve_p = sub.add_parser("serve", help="Run FastAPI server (and serve built dashboard)")
    serve_p.add_argument("--host", default="127.0.0.1")
    serve_p.add_argument("--port", type=int, default=8000)
    serve_p.add_argument("--seed", action="store_true", help="Seed sample data if DB is empty")

    args = parser.parse_args()
    if args.command == "seed":
        cmd_seed(count=args.count, write_file_only=args.file_only)
    elif args.command == "serve":
        if args.seed:
            os.environ["SEED_SAMPLE_DATA"] = "true"
            get_settings.cache_clear()
        uvicorn.run("voiceguard.api.main:app", host=args.host, port=args.port)


if __name__ == "__main__":
    main()
