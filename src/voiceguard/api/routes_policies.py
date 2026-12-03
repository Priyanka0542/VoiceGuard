"""Policy version management endpoints."""

from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from voiceguard.api.deps import get_db_session
from voiceguard.schemas.audit import (
    PolicyCreateRequest,
    PolicyRuleToggleRequest,
    PolicyVersionResponse,
)
from voiceguard.services.policy_service import (
    PolicyAlreadyExistsError,
    PolicyNotFoundError,
    activate_policy,
    create_policy,
    list_policies,
    toggle_policy_rule,
)

router = APIRouter(prefix="/api/v1/policies", tags=["policies"])


@router.get("", response_model=List[PolicyVersionResponse])
def get_policies(db: Session = Depends(get_db_session)) -> List[PolicyVersionResponse]:
    return list_policies(db)


@router.post("", response_model=PolicyVersionResponse, status_code=201)
def create_policy_version(
    payload: PolicyCreateRequest,
    db: Session = Depends(get_db_session),
) -> PolicyVersionResponse:
    try:
        return create_policy(db, payload)
    except PolicyAlreadyExistsError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/{version}/activate", response_model=PolicyVersionResponse)
def activate_policy_version(
    version: str,
    db: Session = Depends(get_db_session),
) -> PolicyVersionResponse:
    try:
        return activate_policy(db, version)
    except PolicyNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.patch("/{version}/rules/{rule_id}", response_model=PolicyVersionResponse)
def toggle_rule_endpoint(
    version: str,
    rule_id: str,
    payload: PolicyRuleToggleRequest,
    db: Session = Depends(get_db_session),
) -> PolicyVersionResponse:
    try:
        return toggle_policy_rule(db, version=version, rule_id=rule_id, enabled=payload.enabled)
    except PolicyNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
