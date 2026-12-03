"""Analytics overview endpoint."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from voiceguard.api.deps import get_db_session
from voiceguard.schemas.audit import AnalyticsOverviewResponse
from voiceguard.services.analytics import get_analytics_overview

router = APIRouter(prefix="/api/v1/analytics", tags=["analytics"])


@router.get("/overview", response_model=AnalyticsOverviewResponse)
def analytics_overview(
    policy_version: Optional[str] = Query(default=None, max_length=32),
    db: Session = Depends(get_db_session),
) -> AnalyticsOverviewResponse:
    return get_analytics_overview(db=db, policy_version=policy_version)
