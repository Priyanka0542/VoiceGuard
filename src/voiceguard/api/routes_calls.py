"""Audited calls and findings query endpoints."""

from __future__ import annotations

from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from voiceguard.api.deps import get_db_session
from voiceguard.schemas.audit import CallDetailResponse, CallListResponse, FindingListResponse
from voiceguard.services.analytics import get_call_detail, list_calls, list_findings

router = APIRouter(prefix="/api/v1", tags=["calls-and-findings"])


@router.get("/calls", response_model=CallListResponse)
def get_calls(
    limit: int = Query(default=25, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    verdict: Optional[str] = Query(default=None, pattern=r"^(?i)(PASS|FLAG|BLOCK)$"),
    severity: Optional[str] = Query(default=None, pattern=r"^(?i)(NONE|LOW|MEDIUM|HIGH|CRITICAL)$"),
    category: Optional[str] = Query(default=None, max_length=48),
    policy_version: Optional[str] = Query(default=None, max_length=32),
    agent_id: Optional[str] = Query(default=None, max_length=64),
    search: Optional[str] = Query(default=None, max_length=128),
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    db: Session = Depends(get_db_session),
) -> CallListResponse:
    return list_calls(
        db=db,
        limit=limit,
        offset=offset,
        verdict=verdict,
        severity=severity,
        category=category,
        policy_version=policy_version,
        agent_id=agent_id,
        search=search,
        date_from=date_from,
        date_to=date_to,
    )


@router.get("/calls/{external_call_id}", response_model=CallDetailResponse)
def get_call_by_id(
    external_call_id: str,
    policy_version: Optional[str] = Query(default=None, max_length=32),
    db: Session = Depends(get_db_session),
) -> CallDetailResponse:
    detail = get_call_detail(db, external_call_id=external_call_id, policy_version=policy_version)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"Call '{external_call_id}' not found.")
    return detail


@router.get("/findings", response_model=FindingListResponse)
def get_findings(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    category: Optional[str] = Query(default=None, max_length=48),
    severity: Optional[str] = Query(default=None, pattern=r"^(?i)(LOW|MEDIUM|HIGH|CRITICAL)$"),
    rule_id: Optional[str] = Query(default=None, max_length=32),
    policy_version: Optional[str] = Query(default=None, max_length=32),
    search: Optional[str] = Query(default=None, max_length=128),
    db: Session = Depends(get_db_session),
) -> FindingListResponse:
    return list_findings(
        db=db,
        limit=limit,
        offset=offset,
        category=category,
        severity=severity,
        rule_id=rule_id,
        policy_version=policy_version,
        search=search,
    )
