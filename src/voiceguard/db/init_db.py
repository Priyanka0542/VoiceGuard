"""Database schema creation and default policy version seeding."""

from __future__ import annotations

import logging
from pathlib import Path

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from voiceguard.config import Settings
from voiceguard.db.models import Base, PolicyVersionModel
from voiceguard.policy.loader import load_policies_from_dir, policy_to_dict

logger = logging.getLogger(__name__)


def init_schema(engine: Engine) -> None:
    """Create database tables if they do not exist."""
    Base.metadata.create_all(bind=engine)


def ensure_policies_seeded(session: Session, settings: Settings) -> None:
    """Load policy JSON files from policies/ directory into DB if missing."""
    policies_dir = Path(settings.voiceguard_policies_dir)
    loaded = load_policies_from_dir(policies_dir)
    if not loaded:
        logger.warning("No policy files found in directory", extra={"ctx": {"dir": str(policies_dir)}})
        return

    existing_versions = set(session.scalars(select(PolicyVersionModel.version)).all())
    any_active = session.scalar(
        select(PolicyVersionModel.id).where(PolicyVersionModel.is_active.is_(True))
    )

    for version, policy_cfg in loaded.items():
        if version in existing_versions:
            continue
        should_activate = (any_active is None) and (
            version == settings.voiceguard_active_policy_version
        )
        row = PolicyVersionModel(
            version=policy_cfg.version,
            name=policy_cfg.name,
            description=policy_cfg.description,
            config_json=policy_to_dict(policy_cfg),
            is_active=should_activate,
        )
        session.add(row)
        if should_activate:
            any_active = row.id

    session.commit()

    # Fallback: if still no active policy, activate the configured or first policy
    if any_active is None:
        first_row = session.scalar(select(PolicyVersionModel).order_by(PolicyVersionModel.version))
        if first_row is not None:
            first_row.is_active = True
            session.commit()
