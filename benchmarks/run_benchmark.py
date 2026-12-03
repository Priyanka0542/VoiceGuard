"""Reproducible 100,000-call benchmark for VoiceGuard.

Generates synthetic conversations (zero real PII), validates schemas,
normalizes transcripts, runs deterministic policy & invariant evaluation,
and optionally benchmarks database persistence. Measures elapsed time,
throughput, p50/p95/p99 latency, error counts, and memory usage.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import platform
import time
import tracemalloc
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import psutil

from voiceguard.config import Settings
from voiceguard.db.init_db import ensure_policies_seeded, init_schema
from voiceguard.db.session import create_db_engine, create_session_factory
from voiceguard.policy.evaluator import PolicyEvaluator
from voiceguard.policy.loader import load_policies_from_dir
from voiceguard.schemas.benchmark import BenchmarkReportSchema
from voiceguard.schemas.conversation import BatchIngestRequest
from voiceguard.services.ingestion import ingest_batch
from voiceguard.services.normalizer import normalize_conversation
from voiceguard.services.synthetic import build_synthetic_conversation, iter_synthetic_requests


def _percentile(sorted_vals: List[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, max(0, math.ceil((pct / 100.0) * len(sorted_vals)) - 1))
    return round(sorted_vals[idx], 4)


def run_pipeline_benchmark(total_calls: int = 100_000, seed: int = 42) -> Dict[str, Any]:
    """Run in-process validation + normalization + policy evaluation across total_calls."""
    policies = load_policies_from_dir(Path("policies"))
    policy = policies["1.0.0"]
    evaluator = PolicyEvaluator(policy)

    process = psutil.Process(os.getpid())
    rss_before_mb = round(process.memory_info().rss / (1024 * 1024), 2)
    tracemalloc.start()

    latencies_ms: List[float] = []
    verdict_counts: Counter[str] = Counter()
    severity_counts: Counter[str] = Counter()
    category_counts: Counter[str] = Counter()
    errors = 0

    wall_start = time.perf_counter()
    for req in iter_synthetic_requests(total_calls, seed=seed):
        t0 = time.perf_counter()
        try:
            norm = normalize_conversation(req)
            out = evaluator.evaluate(norm)
            verdict_counts[out.verdict.value] += 1
            severity_counts[out.highest_severity.value] += 1
            for f in out.findings:
                category_counts[f.category.value] += 1
        except Exception:
            errors += 1
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)

    wall_elapsed_s = time.perf_counter() - wall_start
    _, peak_traced_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    rss_after_mb = round(process.memory_info().rss / (1024 * 1024), 2)

    latencies_ms.sort()
    throughput = total_calls / wall_elapsed_s if wall_elapsed_s > 0 else 0.0

    return {
        "mode": "pipeline_deterministic_audit",
        "total_calls": total_calls,
        "policy_version": policy.version,
        "elapsed_seconds": round(wall_elapsed_s, 3),
        "throughput_calls_per_sec": round(throughput, 2),
        "simulated_daily_capacity": int(throughput * 86_400),
        "latency_ms": {
            "mean": round(sum(latencies_ms) / len(latencies_ms), 4) if latencies_ms else 0.0,
            "p50": _percentile(latencies_ms, 50),
            "p95": _percentile(latencies_ms, 95),
            "p99": _percentile(latencies_ms, 99),
            "max": round(latencies_ms[-1], 4) if latencies_ms else 0.0,
        },
        "errors": errors,
        "memory": {
            "rss_before_mb": rss_before_mb,
            "rss_after_mb": rss_after_mb,
            "peak_python_heap_mb": round(peak_traced_bytes / (1024 * 1024), 2),
        },
        "verdict_distribution": dict(verdict_counts),
        "severity_distribution": dict(severity_counts),
        "finding_category_counts": dict(category_counts),
    }


def run_db_batch_benchmark(
    database_url: str, total_calls: int = 10_000, batch_size: int = 500, seed: int = 101
) -> Dict[str, Any]:
    """Measure end-to-end DB persistence + transaction-safe audit throughput."""
    import random

    settings = Settings(database_url=database_url, seed_sample_data=False)
    engine = create_db_engine(database_url)
    init_schema(engine)
    session_factory = create_session_factory(engine)
    with session_factory() as db:
        ensure_policies_seeded(db, settings)

    rng = random.Random(seed)
    base_time = datetime(2026, 12, 2, 0, 0, 0, tzinfo=timezone.utc)
    batch_latencies_ms: List[float] = []
    created = duplicates = conflicts = errors = 0

    wall_start = time.perf_counter()
    for start_idx in range(1, total_calls + 1, batch_size):
        end_idx = min(total_calls, start_idx + batch_size - 1)
        raw_calls = [
            build_synthetic_conversation(i + 1_000_000, rng, base_time)
            for i in range(start_idx, end_idx + 1)
        ]
        t0 = time.perf_counter()
        with session_factory() as db:
            res = ingest_batch(db, BatchIngestRequest(calls=raw_calls), settings)
            created += res.created
            duplicates += res.duplicates
            conflicts += res.conflicts
            errors += res.errors
        batch_latencies_ms.append((time.perf_counter() - t0) * 1000.0)

    wall_elapsed_s = time.perf_counter() - wall_start
    engine.dispose()
    batch_latencies_ms.sort()

    return {
        "mode": "database_batch_persistence",
        "database_dialect": database_url.split(":")[0],
        "total_calls": total_calls,
        "batch_size": batch_size,
        "elapsed_seconds": round(wall_elapsed_s, 3),
        "throughput_calls_per_sec": round(total_calls / wall_elapsed_s, 2) if wall_elapsed_s else 0.0,
        "batch_latency_ms": {
            "p50": _percentile(batch_latencies_ms, 50),
            "p95": _percentile(batch_latencies_ms, 95),
            "p99": _percentile(batch_latencies_ms, 99),
        },
        "created": created,
        "duplicates": duplicates,
        "conflicts": conflicts,
        "errors": errors,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="VoiceGuard 100k-Call Benchmark")
    parser.add_argument("--calls", type=int, default=100_000)
    parser.add_argument("--db-calls", type=int, default=0)
    parser.add_argument("--database-url", type=str, default=None)
    parser.add_argument("--output", type=Path, default=Path("benchmarks/benchmark_results.json"))
    args = parser.parse_args()

    env_info = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "machine": platform.machine(),
        "cpu_count_logical": os.cpu_count(),
    }

    pipeline_res = run_pipeline_benchmark(total_calls=args.calls)
    report: Dict[str, Any] = {
        "environment": env_info,
        "pipeline_benchmark": pipeline_res,
    }

    if args.db_calls > 0 and args.database_url:
        report["database_benchmark"] = run_db_batch_benchmark(
            database_url=args.database_url,
            total_calls=args.db_calls,
        )

    validated_report = BenchmarkReportSchema.model_validate(report).model_dump()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8") as fh:
        json.dump(validated_report, fh, indent=2)

    print(json.dumps(validated_report, indent=2))


if __name__ == "__main__":
    main()
