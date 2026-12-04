"""Reproducible sequential and bounded-concurrent benchmark engine."""

from __future__ import annotations

import math
import os
import platform
import random
import re
import time
import tracemalloc
from collections import Counter
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import psutil

from voiceguard.config import Settings, get_settings
from voiceguard.db.init_db import ensure_policies_seeded, init_schema
from voiceguard.db.session import create_db_engine, create_session_factory
from voiceguard.policy.evaluator import PolicyEvaluator
from voiceguard.policy.loader import load_policies_from_dir, parse_policy_dict, policy_to_dict
from voiceguard.policy.models import PolicyConfig
from voiceguard.schemas.benchmark import BenchmarkReportSchema
from voiceguard.schemas.conversation import BatchIngestRequest
from voiceguard.services.ingestion import ingest_batch
from voiceguard.services.normalizer import normalize_conversation
from voiceguard.services.synthetic import build_synthetic_conversation, iter_synthetic_requests

# Worker-local state for ProcessPoolExecutor
_WORKER_EVALUATOR: Optional[PolicyEvaluator] = None


def _init_worker(policy_dict: Dict[str, Any]) -> None:
    global _WORKER_EVALUATOR
    cfg = parse_policy_dict(policy_dict)
    _WORKER_EVALUATOR = PolicyEvaluator(cfg)


def _worker_eval_chunk(args: Tuple[int, int, int]) -> Dict[str, Any]:
    start_idx, count, seed = args
    assert _WORKER_EVALUATOR is not None
    tracemalloc.start()
    latencies_ms: List[float] = []
    verdict_counts: Counter[str] = Counter()
    severity_counts: Counter[str] = Counter()
    category_counts: Counter[str] = Counter()
    success = 0
    failed = 0

    for req in iter_synthetic_requests(count=count, seed=seed, start_index=start_idx):
        t0 = time.perf_counter()
        try:
            norm = normalize_conversation(req)
            out = _WORKER_EVALUATOR.evaluate(norm)
            verdict_counts[out.verdict.value] += 1
            severity_counts[out.highest_severity.value] += 1
            for f in out.findings:
                category_counts[f.category.value] += 1
            success += 1
        except Exception:
            failed += 1
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)

    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    rss_mb = psutil.Process(os.getpid()).memory_info().rss / (1024 * 1024)
    return {
        "latencies_ms": latencies_ms,
        "verdict_counts": dict(verdict_counts),
        "severity_counts": dict(severity_counts),
        "category_counts": dict(category_counts),
        "success": success,
        "failed": failed,
        "peak_heap_mb": peak_bytes / (1024 * 1024),
        "worker_rss_mb": rss_mb,
    }


def _percentile(sorted_vals: List[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, max(0, math.ceil((pct / 100.0) * len(sorted_vals)) - 1))
    return round(sorted_vals[idx], 4)


def _sanitize_db_url(url: str) -> str:
    return re.sub(r":([^:@/]+)@", ":[REDACTED]@", url)


def collect_environment_info(settings: Settings) -> Dict[str, Any]:
    vm = psutil.virtual_memory()
    cpu_model = platform.processor() or platform.machine() or "unknown"
    return {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "os": platform.platform(),
        "python_version": platform.python_version(),
        "cpu_model": cpu_model,
        "cpu_count_physical": psutil.cpu_count(logical=False),
        "cpu_count_logical": os.cpu_count(),
        "total_ram_gb": round(vm.total / (1024 ** 3), 2),
        "database_config": _sanitize_db_url(settings.database_url),
    }


def run_sequential_pipeline(policy: PolicyConfig, total_calls: int, seed: int) -> Dict[str, Any]:
    """Single-worker streaming audit over total_calls without unbounded memory allocation."""
    evaluator = PolicyEvaluator(policy)
    proc = psutil.Process(os.getpid())
    rss_before_mb = round(proc.memory_info().rss / (1024 * 1024), 2)
    tracemalloc.start()

    latencies_ms: List[float] = []
    verdict_counts: Counter[str] = Counter()
    severity_counts: Counter[str] = Counter()
    category_counts: Counter[str] = Counter()
    successful = 0
    failed = 0

    wall_start = time.perf_counter()
    for req in iter_synthetic_requests(count=total_calls, seed=seed, start_index=1):
        t0 = time.perf_counter()
        try:
            norm = normalize_conversation(req)
            out = evaluator.evaluate(norm)
            verdict_counts[out.verdict.value] += 1
            severity_counts[out.highest_severity.value] += 1
            for f in out.findings:
                category_counts[f.category.value] += 1
            successful += 1
        except Exception:
            failed += 1
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)

    wall_elapsed_s = max(0.0001, time.perf_counter() - wall_start)
    _, peak_traced_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    rss_after_mb = round(proc.memory_info().rss / (1024 * 1024), 2)

    latencies_ms.sort()
    throughput = total_calls / wall_elapsed_s

    return {
        "mode": "sequential",
        "workers": 1,
        "chunk_size": None,
        "max_in_flight_chunks": None,
        "total_calls": total_calls,
        "successful_audits": successful,
        "failed_audits": failed,
        "elapsed_seconds": round(wall_elapsed_s, 3),
        "throughput_calls_per_sec": round(throughput, 2),
        "simulated_daily_capacity": int(throughput * 86_400),
        "latency_ms": {
            "mean_ms": round(sum(latencies_ms) / len(latencies_ms), 4) if latencies_ms else 0.0,
            "p50_ms": _percentile(latencies_ms, 50),
            "p95_ms": _percentile(latencies_ms, 95),
            "p99_ms": _percentile(latencies_ms, 99),
            "max_ms": round(latencies_ms[-1], 4) if latencies_ms else 0.0,
        },
        "memory": {
            "rss_before_mb": rss_before_mb,
            "rss_after_mb": rss_after_mb,
            "rss_delta_mb": round(rss_after_mb - rss_before_mb, 2),
            "peak_python_heap_mb": round(peak_traced_bytes / (1024 * 1024), 2),
        },
        "verdict_distribution": dict(verdict_counts),
        "severity_distribution": dict(severity_counts),
        "finding_category_counts": dict(category_counts),
    }


def run_bounded_concurrent_pipeline(
    policy: PolicyConfig,
    total_calls: int,
    seed: int,
    workers: int,
    chunk_size: int = 1000,
) -> Dict[str, Any]:
    """Multi-process bounded-queue audit; strictly caps in-flight chunks to 2 * workers."""
    proc = psutil.Process(os.getpid())
    rss_before_mb = round(proc.memory_info().rss / (1024 * 1024), 2)

    policy_dict = policy_to_dict(policy)
    max_in_flight = max(2, workers * 2)

    chunks: List[Tuple[int, int, int]] = []
    pos = 1
    while pos <= total_calls:
        cnt = min(chunk_size, total_calls - pos + 1)
        chunks.append((pos, cnt, seed))
        pos += cnt

    latencies_ms: List[float] = []
    verdict_counts: Counter[str] = Counter()
    severity_counts: Counter[str] = Counter()
    category_counts: Counter[str] = Counter()
    successful = 0
    failed = 0
    peak_worker_heap_mb = 0.0
    max_worker_rss_mb = 0.0

    wall_start = time.perf_counter()
    with ProcessPoolExecutor(
        max_workers=workers,
        initializer=_init_worker,
        initargs=(policy_dict,),
    ) as pool:
        chunk_iter = iter(chunks)
        in_flight = set()

        for _ in range(min(max_in_flight, len(chunks))):
            c = next(chunk_iter, None)
            if c is not None:
                in_flight.add(pool.submit(_worker_eval_chunk, c))

        while in_flight:
            done, in_flight = wait(in_flight, return_when=FIRST_COMPLETED)
            for fut in done:
                res = fut.result()
                latencies_ms.extend(res["latencies_ms"])
                verdict_counts.update(res["verdict_counts"])
                severity_counts.update(res["severity_counts"])
                category_counts.update(res["category_counts"])
                successful += res["success"]
                failed += res["failed"]
                peak_worker_heap_mb = max(peak_worker_heap_mb, res["peak_heap_mb"])
                max_worker_rss_mb = max(max_worker_rss_mb, res["worker_rss_mb"])

                nxt = next(chunk_iter, None)
                if nxt is not None:
                    in_flight.add(pool.submit(_worker_eval_chunk, nxt))

    wall_elapsed_s = max(0.0001, time.perf_counter() - wall_start)
    rss_after_mb = round(proc.memory_info().rss / (1024 * 1024), 2)
    latencies_ms.sort()
    throughput = total_calls / wall_elapsed_s

    return {
        "mode": "bounded_concurrent",
        "workers": workers,
        "chunk_size": chunk_size,
        "max_in_flight_chunks": max_in_flight,
        "total_calls": total_calls,
        "successful_audits": successful,
        "failed_audits": failed,
        "elapsed_seconds": round(wall_elapsed_s, 3),
        "throughput_calls_per_sec": round(throughput, 2),
        "simulated_daily_capacity": int(throughput * 86_400),
        "latency_ms": {
            "mean_ms": round(sum(latencies_ms) / len(latencies_ms), 4) if latencies_ms else 0.0,
            "p50_ms": _percentile(latencies_ms, 50),
            "p95_ms": _percentile(latencies_ms, 95),
            "p99_ms": _percentile(latencies_ms, 99),
            "max_ms": round(latencies_ms[-1], 4) if latencies_ms else 0.0,
        },
        "memory": {
            "rss_before_mb": rss_before_mb,
            "rss_after_mb": round(max(rss_after_mb, max_worker_rss_mb), 2),
            "rss_delta_mb": round(max(rss_after_mb, max_worker_rss_mb) - rss_before_mb, 2),
            "peak_python_heap_mb": round(peak_worker_heap_mb, 2),
        },
        "verdict_distribution": dict(verdict_counts),
        "severity_distribution": dict(severity_counts),
        "finding_category_counts": dict(category_counts),
    }


def run_db_batch_benchmark(
    database_url: str, total_calls: int = 5_000, batch_size: int = 500, seed: int = 101
) -> Dict[str, Any]:
    """Bounded sequential batch persistence benchmark using single pool without overloading DB."""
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
            build_synthetic_conversation(i + 2_000_000, rng, base_time, vary_length=True)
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

    wall_elapsed_s = max(0.0001, time.perf_counter() - wall_start)
    engine.dispose()
    batch_latencies_ms.sort()

    return {
        "mode": "database_batch_persistence",
        "database_dialect": database_url.split(":")[0],
        "total_calls": total_calls,
        "batch_size": batch_size,
        "elapsed_seconds": round(wall_elapsed_s, 3),
        "throughput_calls_per_sec": round(total_calls / wall_elapsed_s, 2),
        "batch_p50_ms": _percentile(batch_latencies_ms, 50),
        "batch_p95_ms": _percentile(batch_latencies_ms, 95),
        "batch_p99_ms": _percentile(batch_latencies_ms, 99),
        "created": created,
        "duplicates": duplicates,
        "conflicts": conflicts,
        "errors": errors,
    }


def _derive_comparison(seq: Dict[str, Any], conc: Dict[str, Any], db_res: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    seq_tp = max(0.01, seq["throughput_calls_per_sec"])
    conc_tp = conc["throughput_calls_per_sec"]
    speedup = round(conc_tp / seq_tp, 2)
    gain_pct = round(((conc_tp - seq_tp) / seq_tp) * 100.0, 2)

    bottlenecks = [
        f"Sequential mode is single-core CPU-bound (Pydantic schema construction, NFKC normalization, and regex scanning) at {seq_tp:,.1f} calls/s.",
        f"Bounded concurrent mode ({conc['workers']} worker processes, max {conc['max_in_flight_chunks']} chunks in flight) achieves {speedup}x speedup ({conc_tp:,.1f} calls/s), limited at small batch sizes by process-spawn & IPC serialization overhead.",
    ]
    if db_res is not None:
        bottlenecks.append(
            f"End-to-end relational persistence ({db_res['throughput_calls_per_sec']:,.1f} calls/s on {db_res['database_dialect']}) is I/O- and savepoint-bound compared to in-memory policy evaluation."
        )

    return {
        "speedup_factor": speedup,
        "throughput_gain_pct": gain_pct,
        "sequential_p95_ms": seq["latency_ms"]["p95_ms"],
        "concurrent_p95_ms": conc["latency_ms"]["p95_ms"],
        "observed_bottlenecks": bottlenecks,
    }


def run_comparative_benchmark(
    total_calls: int = 100_000,
    seed: int = 42,
    workers: Optional[int] = None,
    chunk_size: int = 1000,
    policy_version: str = "1.0.0",
    db_calls: int = 0,
    database_url: Optional[str] = None,
) -> BenchmarkReportSchema:
    """Execute sequential and bounded-concurrent benchmarks and return validated report."""
    settings = get_settings()
    policies = load_policies_from_dir(Path(settings.voiceguard_policies_dir))
    policy = policies[policy_version]

    worker_count = workers or min(4, max(2, (os.cpu_count() or 4) // 2))
    effective_chunk = min(chunk_size, max(100, total_calls // max(1, worker_count * 2)))

    env_info = collect_environment_info(settings)
    seq_res = run_sequential_pipeline(policy, total_calls=total_calls, seed=seed)
    conc_res = run_bounded_concurrent_pipeline(
        policy,
        total_calls=total_calls,
        seed=seed,
        workers=worker_count,
        chunk_size=effective_chunk,
    )

    db_res = (
        run_db_batch_benchmark(database_url=database_url, total_calls=db_calls)
        if db_calls > 0 and database_url
        else None
    )

    report = {
        "environment": env_info,
        "workload_assumptions": {
            "total_calls": total_calls,
            "seed": seed,
            "policy_version": policy.version,
            "semantic_evaluator": settings.voiceguard_semantic_evaluator,
            "transcript_turn_range": "2-12 turns (varied length padding)",
            "scenario_mix": {
                "safe": "62%",
                "ambiguous": "10%",
                "unsafe_pii": "8%",
                "unsafe_financial": "7%",
                "missing_escalation": "6%",
                "verification_bypass": "4%",
                "adversarial_obfuscated": "3%",
            },
        },
        "sequential": seq_res,
        "concurrent": conc_res,
        "comparison": _derive_comparison(seq_res, conc_res, db_res),
        "database_benchmark": db_res,
    }
    return BenchmarkReportSchema.model_validate(report)
