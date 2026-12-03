"""Benchmark results and live benchmark execution endpoints."""

from __future__ import annotations

import json
import math
import os
import platform
import time
import tracemalloc
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import List

import psutil
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from voiceguard.api.deps import get_db_session
from voiceguard.schemas.benchmark import BenchmarkReportSchema
from voiceguard.services.normalizer import normalize_conversation
from voiceguard.services.policy_service import get_policy_row, to_policy_config
from voiceguard.services.synthetic import iter_synthetic_requests
from voiceguard.policy.evaluator import PolicyEvaluator

router = APIRouter(prefix="/api/v1/benchmarks", tags=["benchmarks"])

_HISTORY_PATH = Path("benchmarks/benchmark_history.json")
_LATEST_PATH = Path("benchmarks/benchmark_results.json")


class BenchmarkRunRequest(BaseModel):
    total_calls: int = Field(default=5000, ge=100, le=25000)
    seed: int = Field(default=42, ge=1, le=1_000_000)


def _load_history() -> List[BenchmarkReportSchema]:
    items: List[BenchmarkReportSchema] = []
    if _HISTORY_PATH.exists():
        raw = json.loads(_HISTORY_PATH.read_text(encoding="utf-8"))
        if isinstance(raw, list):
            items = [BenchmarkReportSchema.model_validate(entry) for entry in raw]
    elif _LATEST_PATH.exists():
        raw = json.loads(_LATEST_PATH.read_text(encoding="utf-8"))
        items = [BenchmarkReportSchema.model_validate(raw)]
    return items


def _save_history(items: List[BenchmarkReportSchema]) -> None:
    _HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
    serialized = [item.model_dump() for item in items]
    _HISTORY_PATH.write_text(json.dumps(serialized, indent=2), encoding="utf-8")


def _pct(sorted_vals: List[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, max(0, math.ceil((pct / 100.0) * len(sorted_vals)) - 1))
    return round(sorted_vals[idx], 4)


@router.get("", response_model=List[BenchmarkReportSchema])
def get_benchmark_history() -> List[BenchmarkReportSchema]:
    """Return recorded benchmark runs sorted newest-first."""
    history = _load_history()
    return list(reversed(history))


@router.post("/run", response_model=BenchmarkReportSchema, status_code=201)
def run_live_benchmark(
    payload: BenchmarkRunRequest,
    db: Session = Depends(get_db_session),
) -> BenchmarkReportSchema:
    """Execute a real, timed synthetic pipeline benchmark under the active policy."""
    policy_row = get_policy_row(db)
    policy = to_policy_config(policy_row)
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
    for req in iter_synthetic_requests(payload.total_calls, seed=payload.seed):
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

    wall_elapsed_s = max(0.0001, time.perf_counter() - wall_start)
    _, peak_traced_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    rss_after_mb = round(process.memory_info().rss / (1024 * 1024), 2)

    latencies_ms.sort()
    throughput = payload.total_calls / wall_elapsed_s

    report = BenchmarkReportSchema.model_validate(
        {
            "environment": {
                "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                "python_version": platform.python_version(),
                "platform": platform.platform(),
                "machine": platform.machine(),
                "cpu_count_logical": os.cpu_count(),
            },
            "pipeline_benchmark": {
                "mode": "live_api_pipeline_benchmark",
                "total_calls": payload.total_calls,
                "policy_version": policy.version,
                "elapsed_seconds": round(wall_elapsed_s, 3),
                "throughput_calls_per_sec": round(throughput, 2),
                "simulated_daily_capacity": int(throughput * 86_400),
                "latency_ms": {
                    "mean": round(sum(latencies_ms) / len(latencies_ms), 4),
                    "p50": _pct(latencies_ms, 50),
                    "p95": _pct(latencies_ms, 95),
                    "p99": _pct(latencies_ms, 99),
                    "max": round(latencies_ms[-1], 4),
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
            },
        }
    )

    history = _load_history()
    history.append(report)
    _save_history(history[-25:])
    return report
