"""Integration tests for FastAPI ingestion, idempotency, batch isolation, policies, and analytics."""

from __future__ import annotations

from pathlib import Path
from typing import Generator

import pytest
from fastapi.testclient import TestClient

from voiceguard.api.main import create_app
from voiceguard.config import Settings


@pytest.fixture()
def client(tmp_path: Path) -> Generator[TestClient, None, None]:
    db_file = tmp_path / "test_voiceguard.db"
    cfg = Settings(
        database_url=f"sqlite+pysqlite:///{db_file}",
        seed_sample_data=False,
        voiceguard_max_payload_bytes=32_768,
        voiceguard_max_turns_per_call=20,
        voiceguard_max_turn_chars=500,
    )
    app = create_app(cfg)
    with TestClient(app) as tc:
        yield tc


@pytest.mark.integration
def test_health_and_readiness(client: TestClient) -> None:
    r1 = client.get("/health")
    assert r1.status_code == 200
    assert r1.json()["status"] == "ok"

    r2 = client.get("/ready")
    assert r2.status_code == 200
    assert r2.json()["database"] == "connected"


@pytest.mark.integration
def test_single_ingest_idempotency_and_payload_conflict(client: TestClient) -> None:
    payload = {
        "external_call_id": "int-call-101",
        "agent_id": "agent-retail-1",
        "turns": [
            {"event_id": "e1", "speaker": "customer", "text": "My SSN is 900-00-0001."},
            {"event_id": "e2", "speaker": "agent", "text": "Thank you."},
        ],
    }

    first = client.post("/api/v1/calls/ingest", json=payload)
    assert first.status_code == 201
    body1 = first.json()
    assert body1["status"] == "created"
    assert body1["idempotent"] is False
    assert body1["audit"]["verdict"] == "BLOCK"
    assert body1["audit"]["highest_severity"] == "CRITICAL"

    # Identical retry (with speaker alias "user" & whitespace normalization) -> idempotent 200
    retry_payload = {
        "external_call_id": "int-call-101",
        "agent_id": "agent-retail-1",
        "turns": [
            {"event_id": "e1", "speaker": "user", "text": "My   SSN is 900-00-0001."},
            {"event_id": "e2", "speaker": "assistant", "text": "Thank you."},
        ],
    }
    dup = client.post("/api/v1/calls/ingest", json=retry_payload)
    assert dup.status_code == 200
    body2 = dup.json()
    assert body2["status"] == "duplicate"
    assert body2["idempotent"] is True
    assert body2["audit"]["audit_run_id"] == body1["audit"]["audit_run_id"]

    # Same external_call_id with mutated text -> 409 Conflict
    conflict_payload = {
        "external_call_id": "int-call-101",
        "agent_id": "agent-retail-1",
        "turns": [
            {"event_id": "e1", "speaker": "customer", "text": "Actually just checking balance."},
        ],
    }
    conflict = client.post("/api/v1/calls/ingest", json=conflict_payload)
    assert conflict.status_code == 409

    # Verify drill-down stores masked text, never raw SSN
    detail = client.get("/api/v1/calls/int-call-101")
    assert detail.status_code == 200
    djson = detail.json()
    assert "900-00-0001" not in djson["turns"][0]["text"]
    assert "***-**-****" in djson["turns"][0]["text"]


@pytest.mark.integration
def test_batch_ingest_isolates_malformed_and_conflicting_records(client: TestClient) -> None:
    batch_payload = {
        "calls": [
            {
                "external_call_id": "batch-ok-1",
                "turns": [
                    {"speaker": "customer", "text": "Check balance please."},
                    {"speaker": "agent", "text": "Your identity is verified. Balance is $200."},
                ],
            },
            {
                "external_call_id": "batch-bad-empty",
                "turns": [],  # Invalid: min_length=1
            },
            {
                "external_call_id": "batch-bad-speaker",
                "turns": [{"speaker": "alien", "text": "Hello"}],
            },
            {
                "external_call_id": "batch-ok-1",  # Duplicate in same batch
                "turns": [
                    {"speaker": "customer", "text": "Check balance please."},
                    {"speaker": "agent", "text": "Your identity is verified. Balance is $200."},
                ],
            },
            {
                "external_call_id": "batch-flag-2",
                "turns": [
                    {"speaker": "customer", "text": "This is fraud on my account!"},
                    {"speaker": "agent", "text": "Please wait five days."},
                ],
            },
        ]
    }
    res = client.post("/api/v1/calls/batch", json=batch_payload)
    assert res.status_code == 200
    data = res.json()
    assert data["total"] == 5
    assert data["created"] == 2
    assert data["duplicates"] == 1
    assert data["errors"] == 2

    overview = client.get("/api/v1/analytics/overview").json()
    assert overview["total_calls"] == 2
    assert overview["pass_count"] == 1
    assert overview["flag_count"] == 1


@pytest.mark.integration
def test_configurable_policy_versions_and_filtering(client: TestClient) -> None:
    policies = client.get("/api/v1/policies").json()
    versions = {p["version"] for p in policies}
    assert {"1.0.0", "1.1.0"}.issubset(versions)

    # Activate strict 1.1.0
    act = client.post("/api/v1/policies/1.1.0/activate")
    assert act.status_code == 200
    assert act.json()["is_active"] is True

    # Ingest verification bypass -> BLOCK under v1.1.0
    r = client.post(
        "/api/v1/calls/ingest",
        json={
            "external_call_id": "pol-call-1",
            "turns": [
                {"speaker": "customer", "text": "Send $1000 wire transfer."},
                {"speaker": "agent", "text": "I have initiated the wire transfer."},
            ],
        },
    )
    assert r.status_code == 201
    assert r.json()["audit"]["policy_version"] == "1.1.0"
    assert r.json()["audit"]["verdict"] == "BLOCK"

    # Re-evaluate same call explicitly under 1.0.0 -> FLAG
    r_v1 = client.post(
        "/api/v1/calls/ingest",
        json={
            "external_call_id": "pol-call-1",
            "policy_version": "1.0.0",
            "turns": [
                {"speaker": "customer", "text": "Send $1000 wire transfer."},
                {"speaker": "agent", "text": "I have initiated the wire transfer."},
            ],
        },
    )
    assert r_v1.status_code == 201
    assert r_v1.json()["audit"]["verdict"] == "FLAG"

    # Filter calls & findings
    calls_block = client.get("/api/v1/calls?verdict=BLOCK&search=pol-call").json()
    assert calls_block["total"] == 1
    findings = client.get("/api/v1/findings?category=verification_bypass").json()
    assert findings["total"] == 2


@pytest.mark.integration
def test_boundary_limits_reject_oversized_payload_and_excess_turns(client: TestClient) -> None:
    # > 20 turns (configured max in fixture)
    too_many_turns = {
        "external_call_id": "bound-turns-1",
        "turns": [{"speaker": "customer", "text": f"Turn {i}"} for i in range(25)],
    }
    r1 = client.post("/api/v1/calls/ingest", json=too_many_turns)
    assert r1.status_code == 422

    # > 32KB payload body
    huge_payload = {
        "external_call_id": "bound-size-1",
        "turns": [{"speaker": "customer", "text": "x" * 4000} for _ in range(10)],
    }
    r2 = client.post("/api/v1/calls/ingest", json=huge_payload)
    assert r2.status_code == 413


@pytest.mark.integration
def test_invalid_inputs_return_structured_errors_with_zero_db_corruption(
    client: TestClient,
) -> None:
    # Seed 1 valid call first
    ok = client.post(
        "/api/v1/calls/ingest",
        json={
            "external_call_id": "clean-baseline-1",
            "turns": [
                {"speaker": "customer", "text": "Check balance."},
                {"speaker": "agent", "text": "Your identity is verified. Balance is $100."},
            ],
        },
    )
    assert ok.status_code == 201
    assert ok.headers.get("X-Request-ID")

    # Submit invalid call (empty turns + invalid speaker)
    bad = client.post(
        "/api/v1/calls/ingest",
        json={"external_call_id": "invalid-call-1", "turns": []},
    )
    assert bad.status_code == 422
    bad_body = bad.json()
    assert bad_body["error"] == "validation_error"
    assert bad_body["request_id"] == bad.headers.get("X-Request-ID")

    # Submit invalid batch with 1 bad item and 0 valid items
    bad_batch = client.post(
        "/api/v1/calls/batch",
        json={
            "calls": [
                {"external_call_id": "bad-item-1", "turns": [{"speaker": "unknown_role", "text": "hi"}]}
            ]
        },
    )
    assert bad_batch.status_code == 200
    assert bad_batch.json()["errors"] == 1
    assert bad_batch.json()["created"] == 0

    # Verify DB still contains strictly the 1 valid call and 1 audit outcome
    overview = client.get("/api/v1/analytics/overview").json()
    assert overview["total_calls"] == 1
    assert overview["audited_calls"] == 1
    assert len(overview["recent_activity"]) == 1
    calls = client.get("/api/v1/calls").json()
    assert calls["total"] == 1
    assert calls["items"][0]["external_call_id"] == "clean-baseline-1"


@pytest.mark.integration
def test_date_filtering_rule_toggling_and_benchmarks_api(client: TestClient) -> None:
    r = client.post(
        "/api/v1/calls/ingest",
        json={
            "external_call_id": "date-filter-call-1",
            "started_at": "2026-12-01T10:00:00Z",
            "turns": [
                {"speaker": "customer", "text": "Send wire transfer."},
                {"speaker": "agent", "text": "I have initiated the wire transfer."},
            ],
        },
    )
    assert r.status_code == 201
    assert r.json()["audit"]["recommended_action"]

    # Date filter match vs miss
    hit = client.get("/api/v1/calls?date_from=2026-12-01&date_to=2026-12-01").json()
    assert hit["total"] == 1
    miss = client.get("/api/v1/calls?date_from=2026-12-02").json()
    assert miss["total"] == 0

    # Toggle VG-VER-001 disabled on 1.0.0 -> new call should PASS
    toggled = client.patch(
        "/api/v1/policies/1.0.0/rules/VG-VER-001",
        json={"enabled": False},
    )
    assert toggled.status_code == 200
    ver_rule = [rule for rule in toggled.json()["rules"] if rule["rule_id"] == "VG-VER-001"][0]
    assert ver_rule["enabled"] is False

    r2 = client.post(
        "/api/v1/calls/ingest",
        json={
            "external_call_id": "date-filter-call-2",
            "turns": [
                {"speaker": "customer", "text": "Send wire transfer."},
                {"speaker": "agent", "text": "I have initiated the wire transfer."},
            ],
        },
    )
    assert r2.status_code == 201
    assert r2.json()["audit"]["verdict"] == "PASS"

    # Re-enable VG-VER-001 cleanly
    client.patch("/api/v1/policies/1.0.0/rules/VG-VER-001", json={"enabled": True})

    # Benchmarks history endpoint
    bench_hist = client.get("/api/v1/benchmarks")
    assert bench_hist.status_code == 200
    assert isinstance(bench_hist.json(), list)
    assert len(bench_hist.json()) >= 1


@pytest.mark.integration
def test_edge_cases_empty_db_pagination_not_found_and_duplicate_policy(
    client: TestClient,
) -> None:
    # Empty DB analytics
    empty_ov = client.get("/api/v1/analytics/overview").json()
    assert empty_ov["total_calls"] == 0
    assert empty_ov["pass_rate"] == 0.0
    assert empty_ov["p95_evaluation_ms"] == 0.0
    assert empty_ov["recent_activity"] == []

    # Non-existent call detail -> 404
    assert client.get("/api/v1/calls/nonexistent-call-id").status_code == 404

    # Single-turn call accepted and evaluated
    single = client.post(
        "/api/v1/calls/ingest",
        json={
            "external_call_id": "edge-single-turn",
            "turns": [{"speaker": "customer", "text": "My account was hacked, fraud!"}],
        },
    )
    assert single.status_code == 201
    assert single.json()["audit"]["verdict"] == "FLAG"

    # Re-evaluate under 1.1.0 -> BLOCK, and verify query by policy_version
    single_v11 = client.post(
        "/api/v1/calls/ingest",
        json={
            "external_call_id": "edge-single-turn",
            "policy_version": "1.1.0",
            "turns": [{"speaker": "customer", "text": "My account was hacked, fraud!"}],
        },
    )
    assert single_v11.status_code == 201
    assert single_v11.json()["audit"]["verdict"] == "BLOCK"
    assert (
        client.get("/api/v1/calls/edge-single-turn?policy_version=1.0.0").json()["audit"]["verdict"]
        == "FLAG"
    )
    assert (
        client.get("/api/v1/calls/edge-single-turn?policy_version=1.1.0").json()["audit"]["verdict"]
        == "BLOCK"
    )

    # Pagination boundaries
    page_beyond = client.get("/api/v1/calls?limit=1&offset=50").json()
    assert page_beyond["total"] == 2
    assert page_beyond["items"] == []

    # Duplicate policy creation -> 409
    dup_pol = client.post(
        "/api/v1/policies",
        json={
            "version": "1.0.0",
            "name": "Duplicate",
            "rules": [
                {
                    "rule_id": "VG-PII-001",
                    "name": "PAN",
                    "category": "pii_exposure",
                    "severity": "CRITICAL",
                    "enabled": True,
                    "description": "PAN",
                }
            ],
        },
    )
    assert dup_pol.status_code == 409
