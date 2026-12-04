"""Benchmark results and live comparative benchmark execution endpoints."""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import List

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from voiceguard.api.deps import get_db_session
from voiceguard.schemas.benchmark import BenchmarkReportSchema
from voiceguard.services.benchmark_runner import run_comparative_benchmark
from voiceguard.services.policy_service import get_policy_row

router = APIRouter(prefix="/api/v1/benchmarks", tags=["benchmarks"])

_HISTORY_PATH = Path("benchmarks/benchmark_history.json")
_LATEST_PATH = Path("benchmarks/benchmark_results.json")
_HISTORY_LOCK = threading.Lock()


class BenchmarkRunRequest(BaseModel):
    total_calls: int = Field(default=5000, ge=200, le=25000)
    seed: int = Field(default=42, ge=1, le=1_000_000)
    workers: int = Field(default=4, ge=2, le=8)


def _load_history() -> List[BenchmarkReportSchema]:
    items: List[BenchmarkReportSchema] = []
    if _HISTORY_PATH.exists():
        raw = json.loads(_HISTORY_PATH.read_text(encoding="utf-8"))
        if isinstance(raw, list):
            for entry in raw:
                try:
                    items.append(BenchmarkReportSchema.model_validate(entry))
                except Exception:
                    continue
    if not items and _LATEST_PATH.exists():
        try:
            raw = json.loads(_LATEST_PATH.read_text(encoding="utf-8"))
            items = [BenchmarkReportSchema.model_validate(raw)]
        except Exception:
            items = []
    return items


def _save_history(items: List[BenchmarkReportSchema]) -> None:
    _HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
    serialized = [item.model_dump() for item in items[-25:]]
    tmp_path = _HISTORY_PATH.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(serialized, indent=2), encoding="utf-8")
    os.replace(tmp_path, _HISTORY_PATH)


@router.get("", response_model=List[BenchmarkReportSchema])
def get_benchmark_history() -> List[BenchmarkReportSchema]:
    """Return recorded comparative benchmark runs sorted newest-first."""
    with _HISTORY_LOCK:
        return list(reversed(_load_history()))


@router.post("/run", response_model=BenchmarkReportSchema, status_code=201)
def run_live_benchmark(
    payload: BenchmarkRunRequest,
    db: Session = Depends(get_db_session),
) -> BenchmarkReportSchema:
    """Execute a real, timed sequential + bounded-concurrent benchmark under active policy."""
    policy_row = get_policy_row(db)
    report = run_comparative_benchmark(
        total_calls=payload.total_calls,
        seed=payload.seed,
        workers=payload.workers,
        policy_version=policy_row.version,
    )
    with _HISTORY_LOCK:
        history = _load_history()
        history.append(report)
        _save_history(history)
    return report
