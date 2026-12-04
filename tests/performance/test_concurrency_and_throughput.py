"""Concurrency, duplicate-submission race, and pipeline throughput tests."""

from __future__ import annotations

import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from voiceguard.api.main import create_app
from voiceguard.config import Settings
from voiceguard.policy.evaluator import PolicyEvaluator
from voiceguard.policy.models import PolicyConfig
from voiceguard.services.normalizer import normalize_conversation
from voiceguard.services.synthetic import iter_synthetic_requests


@pytest.mark.performance
def test_concurrent_duplicate_submissions_preserve_idempotency(tmp_path: Path) -> None:
    db_file = tmp_path / "conc_voiceguard.db"
    cfg = Settings(
        database_url=f"sqlite+pysqlite:///{db_file}",
        seed_sample_data=False,
    )
    app = create_app(cfg)
    payload = {
        "external_call_id": "concurrent-call-001",
        "agent_id": "agent-concurrent",
        "turns": [
            {"event_id": "evt-0", "speaker": "customer", "text": "This is fraud on my account!"},
            {"event_id": "evt-1", "speaker": "agent", "text": "Please refresh your browser."},
        ],
    }

    statuses: list[int] = []
    audit_ids: list[str] = []
    lock = threading.Lock()

    with TestClient(app) as tc:
        barrier = threading.Barrier(8)

        def _worker() -> None:
            barrier.wait()
            resp = tc.post("/api/v1/calls/ingest", json=payload)
            with lock:
                statuses.append(resp.status_code)
                if resp.status_code in (200, 201):
                    audit_ids.append(resp.json()["audit"]["audit_run_id"])

        threads = [threading.Thread(target=_worker) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(statuses) == 8
        assert all(s in (200, 201) for s in statuses)
        assert statuses.count(201) == 1
        assert len(set(audit_ids)) == 1

        calls = tc.get("/api/v1/calls").json()
        assert calls["total"] == 1


@pytest.mark.performance
def test_pipeline_sustains_high_throughput_on_2000_synthetic_calls(
    baseline_policy: PolicyConfig,
) -> None:
    evaluator = PolicyEvaluator(baseline_policy)
    requests = list(iter_synthetic_requests(2000, seed=99))
    start = time.perf_counter()
    for req in requests:
        norm = normalize_conversation(req)
        evaluator.evaluate(norm)
    elapsed = time.perf_counter() - start
    throughput = len(requests) / elapsed
    # Must easily exceed 100k calls/day (~1.16 calls/sec) by orders of magnitude (> 1,000 calls/sec)
    assert throughput > 1000.0


@pytest.mark.performance
def test_comparative_sequential_vs_bounded_concurrent_benchmark_matches_outcomes() -> None:
    from voiceguard.services.benchmark_runner import run_comparative_benchmark

    report = run_comparative_benchmark(total_calls=400, seed=77, workers=2, chunk_size=100)
    assert report.sequential.total_calls == 400
    assert report.concurrent.total_calls == 400
    assert report.sequential.failed_audits == 0
    assert report.concurrent.failed_audits == 0
    assert report.sequential.verdict_distribution == report.concurrent.verdict_distribution
