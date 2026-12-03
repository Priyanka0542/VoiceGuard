"""Health and database readiness probes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from voiceguard import __version__
from voiceguard.api.deps import get_db_session

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict:
    """Liveness probe."""
    return {"status": "ok", "service": "voiceguard", "version": __version__}


@router.get("/ready")
def ready(db: Session = Depends(get_db_session)) -> dict:
    """Readiness probe verifying database connectivity."""
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Database unavailable") from exc
    return {"status": "ready", "database": "connected"}
