"""CLI wrapper for reproducible sequential vs bounded-concurrent 100k-call benchmarks."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import List

from voiceguard.schemas.benchmark import BenchmarkReportSchema
from voiceguard.services.benchmark_runner import run_comparative_benchmark


def main() -> None:
    parser = argparse.ArgumentParser(description="VoiceGuard Comparative 100k-Call Benchmark")
    parser.add_argument("--calls", type=int, default=100_000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--chunk-size", type=int, default=1000)
    parser.add_argument("--policy-version", type=str, default="1.0.0")
    parser.add_argument("--db-calls", type=int, default=0)
    parser.add_argument("--database-url", type=str, default=None)
    parser.add_argument("--output", type=Path, default=Path("benchmarks/benchmark_results.json"))
    parser.add_argument("--history", type=Path, default=Path("benchmarks/benchmark_history.json"))
    args = parser.parse_args()

    report = run_comparative_benchmark(
        total_calls=args.calls,
        seed=args.seed,
        workers=args.workers,
        chunk_size=args.chunk_size,
        policy_version=args.policy_version,
        db_calls=args.db_calls,
        database_url=args.database_url,
    )
    payload = report.model_dump()

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    history: List[dict] = []
    if args.history.exists():
        try:
            existing = json.loads(args.history.read_text(encoding="utf-8"))
            if isinstance(existing, list):
                for item in existing:
                    try:
                        BenchmarkReportSchema.model_validate(item)
                        history.append(item)
                    except Exception:
                        continue
        except Exception:
            history = []
    history.append(payload)
    args.history.write_text(json.dumps(history[-25:], indent=2), encoding="utf-8")

    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()
