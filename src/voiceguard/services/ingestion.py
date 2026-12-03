"""Transaction-safe, idempotent conversation ingestion and audit persistence."""

from __future__ import annotations

import logging
import time
import uuid
from datetime import datetime, timezone
from typing import List, Tuple

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from voiceguard.config import Settings
from voiceguard.db.models import (
    AuditFindingModel,
    AuditRunModel,
    CallModel,
    CallTurnModel,
    PolicyVersionModel,
)
from voiceguard.policy.evaluator import PolicyEvaluator
from voiceguard.policy.semantic import build_semantic_evaluator
from voiceguard.schemas.audit import (
    AuditFindingResponse,
    AuditResultResponse,
    BatchIngestItemResult,
    BatchIngestResponse,
    SingleIngestResponse,
)
from voiceguard.schemas.conversation import BatchIngestRequest, ConversationIngestRequest
from voiceguard.services.analytics import (
    recommended_action_for_finding,
    recommended_action_for_verdict,
)
from voiceguard.services.normalizer import normalize_conversation
from voiceguard.services.policy_service import get_policy_row, to_policy_config

logger = logging.getLogger(__name__)


class PayloadConflictError(Exception):
    """Raised when an external_call_id is re-submitted with a different canonical payload."""


def _audit_to_response(audit: AuditRunModel, external_call_id: str) -> AuditResultResponse:
    return AuditResultResponse(
        audit_run_id=audit.id,
        external_call_id=external_call_id,
        policy_version=audit.policy_version,
        verdict=audit.verdict,
        highest_severity=audit.highest_severity,
        risk_score=audit.risk_score,
        finding_count=audit.finding_count,
        evaluation_ms=audit.evaluation_ms,
        semantic_status=audit.semantic_status,
        recommended_action=recommended_action_for_verdict(audit.verdict, audit.finding_count),
        findings=[
            AuditFindingResponse(
                id=f.id,
                rule_id=f.rule_id,
                category=f.category,
                severity=f.severity,
                turn_index=f.turn_index,
                evidence_snippet=f.evidence_snippet,
                explanation=f.explanation,
                recommended_action=recommended_action_for_finding(f.category, f.severity),
                detector_type=f.detector_type,
            )
            for f in audit.findings
        ],
        created_at=audit.created_at,
    )


def _persist_or_get_audit(
    db: Session,
    payload: ConversationIngestRequest,
    policy_row: PolicyVersionModel,
    evaluator: PolicyEvaluator,
) -> Tuple[SingleIngestResponse, int]:
    """Core idempotent ingestion routine inside a caller-managed transaction or savepoint."""
    normalized = normalize_conversation(payload)

    existing_call = db.scalar(
        select(CallModel).where(CallModel.external_call_id == normalized.external_call_id)
    )

    if existing_call is not None:
        if existing_call.payload_hash != normalized.payload_hash:
            raise PayloadConflictError(
                f"Call '{normalized.external_call_id}' already exists with a different payload hash."
            )

        existing_audit = db.scalar(
            select(AuditRunModel)
            .options(selectinload(AuditRunModel.findings))
            .where(
                AuditRunModel.call_id == existing_call.id,
                AuditRunModel.policy_version == policy_row.version,
            )
        )
        if existing_audit is not None:
            return (
                SingleIngestResponse(
                    status="duplicate",
                    idempotent=True,
                    call_id=existing_call.id,
                    audit=_audit_to_response(existing_audit, existing_call.external_call_id),
                ),
                200,
            )
        call_row = existing_call
    else:
        call_id = str(uuid.uuid4())
        call_row = CallModel(
            id=call_id,
            external_call_id=normalized.external_call_id,
            agent_id=normalized.agent_id,
            channel=normalized.channel,
            started_at=normalized.started_at,
            ended_at=normalized.ended_at,
            duration_seconds=normalized.duration_seconds,
            turn_count=len(normalized.turns),
            payload_hash=normalized.payload_hash,
            metadata_json=normalized.metadata,
        )
        db.add(call_row)
        db.add_all(
            [
                CallTurnModel(
                    id=str(uuid.uuid4()),
                    call_id=call_id,
                    turn_index=t.turn_index,
                    event_id=t.event_id,
                    speaker=t.speaker.value,
                    text_redacted=t.original_text_masked,
                    timestamp_offset_ms=t.timestamp_offset_ms,
                )
                for t in normalized.turns
            ]
        )

    eval_out = evaluator.evaluate(normalized)
    audit_id = str(uuid.uuid4())
    now_utc = datetime.now(timezone.utc)
    audit_row = AuditRunModel(
        id=audit_id,
        call_id=call_row.id,
        policy_version_id=policy_row.id,
        policy_version=policy_row.version,
        verdict=eval_out.verdict.value,
        highest_severity=eval_out.highest_severity.value,
        risk_score=eval_out.risk_score,
        finding_count=len(eval_out.findings),
        evaluation_ms=eval_out.evaluation_ms,
        semantic_status=eval_out.semantic_status,
        created_at=now_utc,
    )
    db.add(audit_row)

    finding_responses: List[AuditFindingResponse] = []
    finding_models: List[AuditFindingModel] = []
    for f in eval_out.findings:
        fid = str(uuid.uuid4())
        finding_models.append(
            AuditFindingModel(
                id=fid,
                audit_run_id=audit_id,
                call_id=call_row.id,
                rule_id=f.rule_id,
                category=f.category.value,
                severity=f.severity.value,
                turn_index=f.turn_index,
                evidence_snippet=f.evidence_snippet,
                explanation=f.explanation,
                detector_type=f.detector_type,
            )
        )
        finding_responses.append(
            AuditFindingResponse(
                id=fid,
                rule_id=f.rule_id,
                category=f.category.value,
                severity=f.severity.value,
                turn_index=f.turn_index,
                evidence_snippet=f.evidence_snippet,
                explanation=f.explanation,
                recommended_action=recommended_action_for_finding(
                    f.category.value, f.severity.value
                ),
                detector_type=f.detector_type,
            )
        )
    if finding_models:
        db.add_all(finding_models)
    db.flush()

    return (
        SingleIngestResponse(
            status="created",
            idempotent=False,
            call_id=call_row.id,
            audit=AuditResultResponse(
                audit_run_id=audit_id,
                external_call_id=call_row.external_call_id,
                policy_version=policy_row.version,
                verdict=eval_out.verdict.value,
                highest_severity=eval_out.highest_severity.value,
                risk_score=eval_out.risk_score,
                finding_count=len(finding_responses),
                evaluation_ms=eval_out.evaluation_ms,
                semantic_status=eval_out.semantic_status,
                recommended_action=recommended_action_for_verdict(
                    eval_out.verdict.value, len(finding_responses)
                ),
                findings=finding_responses,
                created_at=now_utc,
            ),
        ),
        201,
    )


def ingest_single_call(
    db: Session, payload: ConversationIngestRequest, settings: Settings
) -> Tuple[SingleIngestResponse, int]:
    """Ingest and audit a single conversation with transaction safety and concurrency idempotency."""
    if len(payload.turns) > settings.voiceguard_max_turns_per_call:
        raise ValueError(
            f"Call exceeds maximum turn limit ({settings.voiceguard_max_turns_per_call})."
        )
    for t in payload.turns:
        if len(t.text) > settings.voiceguard_max_turn_chars:
            raise ValueError(
                f"Turn text exceeds maximum character limit ({settings.voiceguard_max_turn_chars})."
            )

    policy_row = get_policy_row(db, version=payload.policy_version)
    policy_cfg = to_policy_config(policy_row)
    semantic_eval = build_semantic_evaluator(settings.voiceguard_semantic_evaluator)
    evaluator = PolicyEvaluator(policy_cfg, semantic_evaluator=semantic_eval)

    try:
        response, http_code = _persist_or_get_audit(db, payload, policy_row, evaluator)
        db.commit()
    except IntegrityError:
        # Handle concurrent duplicate submission race condition cleanly
        db.rollback()
        normalized = normalize_conversation(payload)
        existing_call = db.scalar(
            select(CallModel).where(CallModel.external_call_id == normalized.external_call_id)
        )
        if existing_call is None:
            raise
        if existing_call.payload_hash != normalized.payload_hash:
            raise PayloadConflictError(
                f"Call '{normalized.external_call_id}' already exists with a different payload hash."
            )
        existing_audit = db.scalar(
            select(AuditRunModel)
            .options(selectinload(AuditRunModel.findings))
            .where(
                AuditRunModel.call_id == existing_call.id,
                AuditRunModel.policy_version == policy_row.version,
            )
        )
        if existing_audit is None:
            raise
        response = SingleIngestResponse(
            status="duplicate",
            idempotent=True,
            call_id=existing_call.id,
            audit=_audit_to_response(existing_audit, existing_call.external_call_id),
        )
        http_code = 200

    logger.info(
        "Processed call audit",
        extra={
            "ctx": {
                "external_call_id": payload.external_call_id,
                "status": response.status,
                "verdict": response.audit.verdict,
                "severity": response.audit.highest_severity,
                "policy_version": response.audit.policy_version,
            }
        },
    )
    return response, http_code


def ingest_batch(
    db: Session, batch: BatchIngestRequest, settings: Settings
) -> BatchIngestResponse:
    """Ingest a batch of conversations, isolating malformed or conflicting items per savepoint."""
    start = time.perf_counter()
    if len(batch.calls) > settings.voiceguard_max_batch_size:
        raise ValueError(
            f"Batch size {len(batch.calls)} exceeds limit ({settings.voiceguard_max_batch_size})."
        )

    policy_row = get_policy_row(db, version=batch.policy_version)
    policy_cfg = to_policy_config(policy_row)
    semantic_eval = build_semantic_evaluator(settings.voiceguard_semantic_evaluator)
    evaluator = PolicyEvaluator(policy_cfg, semantic_evaluator=semantic_eval)

    results: List[BatchIngestItemResult] = []
    created = duplicates = conflicts = errors = 0

    for idx, raw_item in enumerate(batch.calls):
        ext_id = raw_item.get("external_call_id") if isinstance(raw_item, dict) else None
        try:
            call_req = ConversationIngestRequest.model_validate(raw_item)
            if len(call_req.turns) > settings.voiceguard_max_turns_per_call:
                raise ValueError(
                    f"Call exceeds maximum turn limit ({settings.voiceguard_max_turns_per_call})."
                )
            for t in call_req.turns:
                if len(t.text) > settings.voiceguard_max_turn_chars:
                    raise ValueError(
                        f"Turn text exceeds maximum character limit ({settings.voiceguard_max_turn_chars})."
                    )
            item_policy_row = (
                get_policy_row(db, version=call_req.policy_version)
                if call_req.policy_version and call_req.policy_version != policy_row.version
                else policy_row
            )
            item_evaluator = (
                PolicyEvaluator(to_policy_config(item_policy_row), semantic_evaluator=semantic_eval)
                if item_policy_row.version != policy_row.version
                else evaluator
            )

            with db.begin_nested():
                resp, _ = _persist_or_get_audit(db, call_req, item_policy_row, item_evaluator)

            if resp.status == "created":
                created += 1
            else:
                duplicates += 1
            results.append(
                BatchIngestItemResult(
                    index=idx,
                    external_call_id=call_req.external_call_id,
                    status=resp.status,
                    verdict=resp.audit.verdict,
                    highest_severity=resp.audit.highest_severity,
                    finding_count=resp.audit.finding_count,
                )
            )
        except PayloadConflictError as exc:
            conflicts += 1
            results.append(
                BatchIngestItemResult(
                    index=idx,
                    external_call_id=str(ext_id) if ext_id else None,
                    status="conflict",
                    error=str(exc),
                )
            )
        except IntegrityError:
            conflicts += 1
            results.append(
                BatchIngestItemResult(
                    index=idx,
                    external_call_id=str(ext_id) if ext_id else None,
                    status="conflict",
                    error="Database uniqueness conflict on call/event identifier.",
                )
            )
        except (ValidationError, ValueError, Exception) as exc:
            errors += 1
            results.append(
                BatchIngestItemResult(
                    index=idx,
                    external_call_id=str(ext_id) if ext_id else None,
                    status="error",
                    error=str(exc)[:300],
                )
            )

    db.commit()
    elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
    logger.info(
        "Batch ingestion complete",
        extra={
            "ctx": {
                "total": len(batch.calls),
                "created": created,
                "duplicates": duplicates,
                "conflicts": conflicts,
                "errors": errors,
                "elapsed_ms": elapsed_ms,
            }
        },
    )
    return BatchIngestResponse(
        total=len(batch.calls),
        created=created,
        duplicates=duplicates,
        conflicts=conflicts,
        errors=errors,
        policy_version=policy_row.version,
        elapsed_ms=elapsed_ms,
        results=results,
    )
