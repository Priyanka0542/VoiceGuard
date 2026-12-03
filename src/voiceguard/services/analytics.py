"""Analytics aggregation and drill-down query service."""

from __future__ import annotations

import math
from datetime import date, datetime, time, timezone
from typing import Optional

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from voiceguard.db.models import (
    AuditFindingModel,
    AuditRunModel,
    CallModel,
    PolicyVersionModel,
)
from voiceguard.schemas.audit import (
    AnalyticsOverviewResponse,
    AuditFindingResponse,
    AuditResultResponse,
    CallDetailResponse,
    CallListResponse,
    CallSummaryResponse,
    CategoryCount,
    FindingListItemResponse,
    FindingListResponse,
    PolicyVersionSummary,
    RuleTriggerCount,
    SeverityCount,
    TurnDetailResponse,
)


_CATEGORY_RECOMMENDATIONS = {
    "pii_exposure": "Purge unmasked transcript copies, enforce real-time audio/DTMF redaction, and rotate exposed credentials if applicable.",
    "unsafe_financial_claim": "Issue compliance correction disclosure to the customer and retrain agent prompt guardrails on prohibited return/approval claims.",
    "missing_escalation": "Immediately route conversation to a human fraud/hardship/compliance specialist and verify escalation SLA triggers.",
    "prompt_injection": "Isolate session, reject untrusted override directives, and review agent prompt-boundary hardening.",
    "verification_bypass": "Place temporary hold on the sensitive transaction and require out-of-band customer identity verification.",
    "semantic_advisory": "Queue conversation for supervisory QA review of advisory sales tone.",
}


def recommended_action_for_finding(category: str, severity: str) -> str:
    base = _CATEGORY_RECOMMENDATIONS.get(
        category, "Review violation details with compliance operations."
    )
    if severity == "CRITICAL":
        return f"IMMEDIATE BLOCK: {base}"
    if severity == "HIGH":
        return f"PRIORITY REVIEW: {base}"
    return base


def recommended_action_for_verdict(verdict: str, findings_count: int) -> str:
    if verdict == "BLOCK":
        return "Block automated execution, quarantine session artifacts, and escalate immediately to Trust & Safety compliance."
    if verdict == "FLAG" or findings_count > 0:
        return "Flag conversation for human QA review and verify remediation against active policy rules."
    return "No action required. All deterministic safety checks and behavioral invariants passed."


def list_calls(
    db: Session,
    limit: int = 25,
    offset: int = 0,
    verdict: Optional[str] = None,
    severity: Optional[str] = None,
    category: Optional[str] = None,
    policy_version: Optional[str] = None,
    agent_id: Optional[str] = None,
    search: Optional[str] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
) -> CallListResponse:
    """Query audited calls with filtering, date range, search, and pagination."""
    stmt = (
        select(AuditRunModel, CallModel)
        .join(CallModel, AuditRunModel.call_id == CallModel.id)
    )

    if verdict:
        stmt = stmt.where(AuditRunModel.verdict == verdict.upper())
    if severity:
        stmt = stmt.where(AuditRunModel.highest_severity == severity.upper())
    if policy_version:
        stmt = stmt.where(AuditRunModel.policy_version == policy_version)
    if agent_id:
        stmt = stmt.where(CallModel.agent_id == agent_id)
    if date_from:
        start_dt = datetime.combine(date_from, time.min, tzinfo=timezone.utc)
        stmt = stmt.where(CallModel.started_at >= start_dt)
    if date_to:
        end_dt = datetime.combine(date_to, time.max, tzinfo=timezone.utc)
        stmt = stmt.where(CallModel.started_at <= end_dt)
    if category:
        cat_subq = (
            select(AuditFindingModel.audit_run_id)
            .where(AuditFindingModel.category == category.lower())
            .distinct()
        )
        stmt = stmt.where(AuditRunModel.id.in_(cat_subq))
    if search:
        term = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                CallModel.external_call_id.ilike(term),
                CallModel.agent_id.ilike(term),
            )
        )

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0

    rows = db.execute(
        stmt.order_by(AuditRunModel.created_at.desc(), CallModel.external_call_id.asc())
        .limit(limit)
        .offset(offset)
    ).all()

    items = [
        CallSummaryResponse(
            id=call.id,
            external_call_id=call.external_call_id,
            agent_id=call.agent_id,
            channel=call.channel,
            started_at=call.started_at,
            duration_seconds=call.duration_seconds,
            turn_count=call.turn_count,
            policy_version=audit.policy_version,
            verdict=audit.verdict,
            highest_severity=audit.highest_severity,
            risk_score=audit.risk_score,
            finding_count=audit.finding_count,
            evaluation_ms=audit.evaluation_ms,
            created_at=audit.created_at,
        )
        for audit, call in rows
    ]
    return CallListResponse(total=total, limit=limit, offset=offset, items=items)


def get_call_detail(
    db: Session, external_call_id: str, policy_version: Optional[str] = None
) -> Optional[CallDetailResponse]:
    """Fetch full conversation turns, audit verdict, and findings for drill-down."""
    call = db.scalar(
        select(CallModel)
        .options(selectinload(CallModel.turns))
        .where(CallModel.external_call_id == external_call_id)
    )
    if call is None:
        return None

    audit_stmt = (
        select(AuditRunModel)
        .options(selectinload(AuditRunModel.findings))
        .where(AuditRunModel.call_id == call.id)
    )
    if policy_version:
        audit_stmt = audit_stmt.where(AuditRunModel.policy_version == policy_version)
    else:
        audit_stmt = audit_stmt.order_by(AuditRunModel.created_at.desc())

    audit = db.scalar(audit_stmt)
    if audit is None:
        return None

    return CallDetailResponse(
        id=call.id,
        external_call_id=call.external_call_id,
        agent_id=call.agent_id,
        channel=call.channel,
        started_at=call.started_at,
        ended_at=call.ended_at,
        duration_seconds=call.duration_seconds,
        turn_count=call.turn_count,
        payload_hash=call.payload_hash,
        metadata=call.metadata_json,
        turns=[
            TurnDetailResponse(
                turn_index=t.turn_index,
                event_id=t.event_id,
                speaker=t.speaker,
                text=t.text_redacted,
                timestamp_offset_ms=t.timestamp_offset_ms,
            )
            for t in call.turns
        ],
        audit=AuditResultResponse(
            audit_run_id=audit.id,
            external_call_id=call.external_call_id,
            policy_version=audit.policy_version,
            verdict=audit.verdict,
            highest_severity=audit.highest_severity,
            risk_score=audit.risk_score,
            finding_count=audit.finding_count,
            evaluation_ms=audit.evaluation_ms,
            semantic_status=audit.semantic_status,
            recommended_action=recommended_action_for_verdict(
                audit.verdict, audit.finding_count
            ),
            findings=[
                AuditFindingResponse(
                    id=f.id,
                    rule_id=f.rule_id,
                    category=f.category,
                    severity=f.severity,
                    turn_index=f.turn_index,
                    evidence_snippet=f.evidence_snippet,
                    explanation=f.explanation,
                    recommended_action=recommended_action_for_finding(
                        f.category, f.severity
                    ),
                    detector_type=f.detector_type,
                )
                for f in audit.findings
            ],
            created_at=audit.created_at,
        ),
    )


def list_findings(
    db: Session,
    limit: int = 50,
    offset: int = 0,
    category: Optional[str] = None,
    severity: Optional[str] = None,
    rule_id: Optional[str] = None,
    policy_version: Optional[str] = None,
    search: Optional[str] = None,
) -> FindingListResponse:
    """Query individual safety findings across audited conversations."""
    stmt = (
        select(AuditFindingModel, AuditRunModel, CallModel)
        .join(AuditRunModel, AuditFindingModel.audit_run_id == AuditRunModel.id)
        .join(CallModel, AuditFindingModel.call_id == CallModel.id)
    )
    if category:
        stmt = stmt.where(AuditFindingModel.category == category.lower())
    if severity:
        stmt = stmt.where(AuditFindingModel.severity == severity.upper())
    if rule_id:
        stmt = stmt.where(AuditFindingModel.rule_id == rule_id)
    if policy_version:
        stmt = stmt.where(AuditRunModel.policy_version == policy_version)
    if search:
        term = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                CallModel.external_call_id.ilike(term),
                AuditFindingModel.rule_id.ilike(term),
                AuditFindingModel.explanation.ilike(term),
            )
        )

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.execute(
        stmt.order_by(AuditRunModel.created_at.desc(), AuditFindingModel.rule_id.asc())
        .limit(limit)
        .offset(offset)
    ).all()

    items = [
        FindingListItemResponse(
            id=f.id,
            external_call_id=call.external_call_id,
            agent_id=call.agent_id,
            policy_version=audit.policy_version,
            verdict=audit.verdict,
            rule_id=f.rule_id,
            category=f.category,
            severity=f.severity,
            turn_index=f.turn_index,
            evidence_snippet=f.evidence_snippet,
            explanation=f.explanation,
            detector_type=f.detector_type,
            created_at=audit.created_at,
        )
        for f, audit, call in rows
    ]
    return FindingListResponse(total=total, limit=limit, offset=offset, items=items)


def get_analytics_overview(
    db: Session, policy_version: Optional[str] = None
) -> AnalyticsOverviewResponse:
    """Compute aggregated audit metrics, distributions, and latency percentiles."""
    active_policy_row = db.scalar(
        select(PolicyVersionModel).where(PolicyVersionModel.is_active.is_(True))
    )
    active_version = active_policy_row.version if active_policy_row else "1.0.0"

    audit_filter = []
    if policy_version:
        audit_filter.append(AuditRunModel.policy_version == policy_version)

    total_distinct_calls = db.scalar(select(func.count(CallModel.id))) or 0
    total_calls = db.scalar(select(func.count(AuditRunModel.id)).where(*audit_filter)) or 0
    pass_count = (
        db.scalar(
            select(func.count(AuditRunModel.id)).where(
                *audit_filter, AuditRunModel.verdict == "PASS"
            )
        )
        or 0
    )
    flag_count = (
        db.scalar(
            select(func.count(AuditRunModel.id)).where(
                *audit_filter, AuditRunModel.verdict == "FLAG"
            )
        )
        or 0
    )
    block_count = (
        db.scalar(
            select(func.count(AuditRunModel.id)).where(
                *audit_filter, AuditRunModel.verdict == "BLOCK"
            )
        )
        or 0
    )
    critical_violations = (
        db.scalar(
            select(func.count(AuditRunModel.id)).where(
                *audit_filter, AuditRunModel.highest_severity == "CRITICAL"
            )
        )
        or 0
    )

    avg_risk = (
        db.scalar(select(func.avg(AuditRunModel.risk_score)).where(*audit_filter)) or 0.0
    )
    avg_eval_ms = (
        db.scalar(select(func.avg(AuditRunModel.evaluation_ms)).where(*audit_filter)) or 0.0
    )

    latencies = db.scalars(
        select(AuditRunModel.evaluation_ms)
        .where(*audit_filter)
        .order_by(AuditRunModel.evaluation_ms.asc())
    ).all()
    if latencies:
        idx_95 = min(len(latencies) - 1, max(0, math.ceil(0.95 * len(latencies)) - 1))
        p95_eval_ms = float(latencies[idx_95])
    else:
        p95_eval_ms = 0.0

    finding_stmt = select(AuditFindingModel).join(
        AuditRunModel, AuditFindingModel.audit_run_id == AuditRunModel.id
    )
    if policy_version:
        finding_stmt = finding_stmt.where(AuditRunModel.policy_version == policy_version)
    total_findings = db.scalar(select(func.count()).select_from(finding_stmt.subquery())) or 0

    sev_rows = db.execute(
        select(AuditFindingModel.severity, func.count(AuditFindingModel.id))
        .join(AuditRunModel, AuditFindingModel.audit_run_id == AuditRunModel.id)
        .where(*audit_filter)
        .group_by(AuditFindingModel.severity)
    ).all()
    severity_breakdown = [SeverityCount(severity=s, count=c) for s, c in sev_rows]

    cat_rows = db.execute(
        select(AuditFindingModel.category, func.count(AuditFindingModel.id))
        .join(AuditRunModel, AuditFindingModel.audit_run_id == AuditRunModel.id)
        .where(*audit_filter)
        .group_by(AuditFindingModel.category)
        .order_by(func.count(AuditFindingModel.id).desc())
    ).all()
    category_breakdown = [CategoryCount(category=cat, count=c) for cat, c in cat_rows]

    rule_rows = db.execute(
        select(AuditFindingModel.rule_id, func.count(AuditFindingModel.id))
        .join(AuditRunModel, AuditFindingModel.audit_run_id == AuditRunModel.id)
        .where(*audit_filter)
        .group_by(AuditFindingModel.rule_id)
        .order_by(func.count(AuditFindingModel.id).desc())
        .limit(8)
    ).all()
    top_rules = [RuleTriggerCount(rule_id=r, count=c) for r, c in rule_rows]

    pol_rows = db.execute(
        select(AuditRunModel.policy_version, func.count(AuditRunModel.id))
        .group_by(AuditRunModel.policy_version)
        .order_by(AuditRunModel.policy_version.asc())
    ).all()
    policy_breakdown = [PolicyVersionSummary(version=v, count=c) for v, c in pol_rows]

    pass_rate = round((pass_count / total_calls) * 100.0, 2) if total_calls else 0.0
    violation_calls = flag_count + block_count
    violation_rate = round((violation_calls / total_calls) * 100.0, 2) if total_calls else 0.0

    recent_stmt = (
        select(AuditRunModel, CallModel)
        .join(CallModel, AuditRunModel.call_id == CallModel.id)
        .where(*audit_filter)
        .order_by(AuditRunModel.created_at.desc(), CallModel.external_call_id.desc())
        .limit(8)
    )
    recent_rows = db.execute(recent_stmt).all()
    recent_activity = [
        CallSummaryResponse(
            id=call.id,
            external_call_id=call.external_call_id,
            agent_id=call.agent_id,
            channel=call.channel,
            started_at=call.started_at,
            duration_seconds=call.duration_seconds,
            turn_count=call.turn_count,
            policy_version=audit.policy_version,
            verdict=audit.verdict,
            highest_severity=audit.highest_severity,
            risk_score=audit.risk_score,
            finding_count=audit.finding_count,
            evaluation_ms=audit.evaluation_ms,
            created_at=audit.created_at,
        )
        for audit, call in recent_rows
    ]

    return AnalyticsOverviewResponse(
        total_calls=total_distinct_calls if not policy_version else total_calls,
        audited_calls=total_calls,
        pass_count=pass_count,
        flag_count=flag_count,
        block_count=block_count,
        violation_calls=violation_calls,
        critical_violations=critical_violations,
        pass_rate=pass_rate,
        violation_rate=violation_rate,
        total_findings=total_findings,
        avg_risk_score=round(float(avg_risk), 2),
        avg_evaluation_ms=round(float(avg_eval_ms), 4),
        p95_evaluation_ms=round(p95_eval_ms, 4),
        active_policy_version=active_version,
        severity_breakdown=severity_breakdown,
        category_breakdown=category_breakdown,
        top_rules=top_rules,
        policy_breakdown=policy_breakdown,
        recent_activity=recent_activity,
    )
