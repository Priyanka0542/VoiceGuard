"""Single and batch conversation ingestion endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from voiceguard.api.deps import get_app_settings, get_db_session
from voiceguard.config import Settings
from voiceguard.schemas.audit import BatchIngestResponse, SingleIngestResponse
from voiceguard.schemas.conversation import BatchIngestRequest, ConversationIngestRequest
from voiceguard.services.ingestion import (
    PayloadConflictError,
    ingest_batch,
    ingest_single_call,
)
from voiceguard.services.policy_service import PolicyNotFoundError

router = APIRouter(prefix="/api/v1/calls", tags=["ingestion"])


@router.post(
    "/ingest",
    response_model=SingleIngestResponse,
    responses={
        200: {"description": "Idempotent duplicate call returned existing audit"},
        201: {"description": "Conversation audited and persisted"},
        404: {"description": "Requested policy version not found"},
        409: {"description": "Call ID already exists with different payload"},
        413: {"description": "Payload exceeds configured size limit"},
    },
)
def ingest_call_endpoint(
    payload: ConversationIngestRequest,
    response: Response,
    db: Session = Depends(get_db_session),
    settings: Settings = Depends(get_app_settings),
) -> SingleIngestResponse:
    try:
        result, http_status = ingest_single_call(db, payload, settings)
        response.status_code = http_status
        return result
    except PolicyNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PayloadConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/batch", response_model=BatchIngestResponse)
def ingest_batch_endpoint(
    payload: BatchIngestRequest,
    db: Session = Depends(get_db_session),
    settings: Settings = Depends(get_app_settings),
) -> BatchIngestResponse:
    try:
        return ingest_batch(db, payload, settings)
    except PolicyNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
