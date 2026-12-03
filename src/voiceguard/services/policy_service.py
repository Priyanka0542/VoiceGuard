"""Policy management service for listing, creating, and activating policy versions."""

from __future__ import annotations

from typing import List, Optional

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from voiceguard.db.models import PolicyVersionModel
from voiceguard.policy.loader import parse_policy_dict
from voiceguard.policy.models import PolicyConfig
from voiceguard.schemas.audit import (
    PolicyCreateRequest,
    PolicyRuleSchema,
    PolicyVersionResponse,
    VerdictPolicySchema,
)


class PolicyNotFoundError(Exception):
    """Raised when a requested policy version does not exist."""


class PolicyAlreadyExistsError(Exception):
    """Raised when attempting to create a duplicate policy version."""


def _to_response(row: PolicyVersionModel) -> PolicyVersionResponse:
    cfg = row.config_json
    vp = cfg.get("verdict_policy", {})
    return PolicyVersionResponse(
        id=row.id,
        version=row.version,
        name=row.name,
        description=row.description,
        is_active=row.is_active,
        verdict_policy=VerdictPolicySchema(
            block_on_severities=vp.get("block_on_severities", ["CRITICAL"]),
            flag_on_severities=vp.get("flag_on_severities", ["LOW", "MEDIUM", "HIGH"]),
            block_risk_score_threshold=vp.get("block_risk_score_threshold", 75),
            flag_risk_score_threshold=vp.get("flag_risk_score_threshold", 20),
        ),
        rules=[PolicyRuleSchema(**r) for r in cfg.get("rules", [])],
        created_at=row.created_at,
    )


def get_policy_row(db: Session, version: Optional[str] = None) -> PolicyVersionModel:
    """Resolve either the requested policy version or the currently active policy."""
    if version:
        row = db.scalar(select(PolicyVersionModel).where(PolicyVersionModel.version == version))
        if row is None:
            raise PolicyNotFoundError(f"Policy version '{version}' was not found.")
        return row

    active = db.scalar(select(PolicyVersionModel).where(PolicyVersionModel.is_active.is_(True)))
    if active is None:
        raise PolicyNotFoundError("No active policy version is configured.")
    return active


def to_policy_config(row: PolicyVersionModel) -> PolicyConfig:
    """Convert stored policy ORM row into executable immutable PolicyConfig."""
    return parse_policy_dict(row.config_json)


def list_policies(db: Session) -> List[PolicyVersionResponse]:
    rows = db.scalars(
        select(PolicyVersionModel).order_by(PolicyVersionModel.created_at.asc(), PolicyVersionModel.version.asc())
    ).all()
    return [_to_response(r) for r in rows]


def create_policy(db: Session, payload: PolicyCreateRequest) -> PolicyVersionResponse:
    existing = db.scalar(
        select(PolicyVersionModel).where(PolicyVersionModel.version == payload.version)
    )
    if existing is not None:
        raise PolicyAlreadyExistsError(f"Policy version '{payload.version}' already exists.")

    config_dict = {
        "version": payload.version,
        "name": payload.name,
        "description": payload.description,
        "verdict_policy": payload.verdict_policy.model_dump(),
        "rules": [r.model_dump() for r in payload.rules],
    }
    # Validate via parser before persisting
    parse_policy_dict(config_dict)

    if payload.activate:
        db.execute(update(PolicyVersionModel).values(is_active=False))

    row = PolicyVersionModel(
        version=payload.version,
        name=payload.name,
        description=payload.description,
        config_json=config_dict,
        is_active=payload.activate,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _to_response(row)


def activate_policy(db: Session, version: str) -> PolicyVersionResponse:
    row = get_policy_row(db, version=version)
    db.execute(update(PolicyVersionModel).values(is_active=False))
    row.is_active = True
    db.commit()
    db.refresh(row)
    return _to_response(row)


def toggle_policy_rule(
    db: Session, version: str, rule_id: str, enabled: bool
) -> PolicyVersionResponse:
    """Enable or disable a configurable rule within a stored policy version."""
    row = get_policy_row(db, version=version)
    cfg = dict(row.config_json)
    rules = [dict(r) for r in cfg.get("rules", [])]
    matched = False
    for r in rules:
        if r.get("rule_id") == rule_id:
            r["enabled"] = bool(enabled)
            matched = True
            break
    if not matched:
        raise PolicyNotFoundError(f"Rule '{rule_id}' not found in policy version '{version}'.")

    cfg["rules"] = rules
    parse_policy_dict(cfg)
    row.config_json = cfg
    # Ensure SQLAlchemy detects JSON mutation cleanly
    from sqlalchemy.orm.attributes import flag_modified

    flag_modified(row, "config_json")
    db.commit()
    db.refresh(row)
    return _to_response(row)
