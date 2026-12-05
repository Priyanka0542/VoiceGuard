"""FastAPI application factory with middleware, lifespan, and error handling."""

from __future__ import annotations

import json
import logging
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from starlette.middleware.base import BaseHTTPMiddleware

from voiceguard import __version__
from voiceguard.api.routes_analytics import router as analytics_router
from voiceguard.api.routes_benchmarks import router as benchmarks_router
from voiceguard.api.routes_calls import router as calls_router
from voiceguard.api.routes_health import router as health_router
from voiceguard.api.routes_ingest import router as ingest_router
from voiceguard.api.routes_policies import router as policies_router
from voiceguard.config import Settings, get_settings
from voiceguard.db.init_db import ensure_policies_seeded, init_schema
from voiceguard.db.models import CallModel
from voiceguard.db.session import create_db_engine, create_session_factory
from voiceguard.logging_config import configure_logging
from voiceguard.schemas.conversation import BatchIngestRequest
from voiceguard.services.ingestion import ingest_batch
from voiceguard.services.synthetic import generate_synthetic_dataset

logger = logging.getLogger(__name__)


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Attach a correlation X-Request-ID header to every response."""

    async def dispatch(self, request: Request, call_next):
        request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response


class PayloadSizeLimitMiddleware(BaseHTTPMiddleware):
    """Reject oversized HTTP request payloads before JSON parsing."""

    def __init__(self, app, max_bytes: int) -> None:
        super().__init__(app)
        self.max_bytes = max_bytes

    async def dispatch(self, request: Request, call_next):
        content_length = request.headers.get("content-length")
        if content_length is not None:
            try:
                parsed_len = int(content_length)
                if parsed_len < 0:
                    return JSONResponse(status_code=400, content={"detail": "Invalid Content-Length header."})
                if parsed_len > self.max_bytes:
                    return JSONResponse(
                        status_code=413,
                        content={"detail": f"Request payload exceeds {self.max_bytes} byte limit."},
                    )
            except ValueError:
                return JSONResponse(status_code=400, content={"detail": "Invalid Content-Length header."})
        body = await request.body()
        if len(body) > self.max_bytes:
            return JSONResponse(
                status_code=413,
                content={"detail": f"Request payload exceeds {self.max_bytes} byte limit."},
            )
        return await call_next(request)


def seed_initial_sample_data(app: FastAPI) -> int:
    """Load sample conversations once if the database currently has zero calls."""
    session_factory = app.state.session_factory
    settings: Settings = app.state.settings
    with session_factory() as db:
        existing_count = db.scalar(select(func.count(CallModel.id))) or 0
        if existing_count > 0:
            return 0
        sample_path = Path("data/sample_conversations.json")
        if sample_path.exists():
            with sample_path.open("r", encoding="utf-8") as fh:
                calls = json.load(fh)
        else:
            calls = generate_synthetic_dataset(count=80, seed=42)
        res = ingest_batch(db, BatchIngestRequest(calls=calls), settings)
        logger.info(
            "Seeded initial sample dataset",
            extra={"ctx": {"created": res.created, "errors": res.errors}},
        )
        return res.created


def create_app(settings: Optional[Settings] = None) -> FastAPI:
    """Create and configure the FastAPI application."""
    cfg = settings or get_settings()
    configure_logging(level=cfg.log_level, redact=cfg.privacy_redact_logs)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        engine = create_db_engine(cfg.database_url)
        session_factory = create_session_factory(engine)
        app.state.settings = cfg
        app.state.engine = engine
        app.state.session_factory = session_factory

        init_schema(engine)
        with session_factory() as db:
            ensure_policies_seeded(db, cfg)

        if cfg.seed_sample_data:
            seed_initial_sample_data(app)

        yield
        engine.dispose()

    app = FastAPI(
        title="VoiceGuard API",
        description="AI Voice Agent Safety & Invariant Verification Framework",
        version=__version__,
        lifespan=lifespan,
    )
    app.state.settings = cfg

    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(PayloadSizeLimitMiddleware, max_bytes=cfg.voiceguard_max_payload_bytes)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
        allow_headers=["*"],
    )

    @app.exception_handler(RequestValidationError)
    async def _validation_exception_handler(request: Request, exc: RequestValidationError):
        req_id = getattr(request.state, "request_id", None)
        sanitized_errors = [
            {"loc": list(err.get("loc", [])), "msg": err.get("msg"), "type": err.get("type")}
            for err in exc.errors()
        ]
        logger.warning(
            "Request validation failed",
            extra={"ctx": {"path": request.url.path, "request_id": req_id, "errors": len(sanitized_errors)}},
        )
        return JSONResponse(
            status_code=422,
            content={"detail": sanitized_errors, "error": "validation_error", "request_id": req_id},
        )

    @app.exception_handler(SQLAlchemyError)
    async def _db_exception_handler(request: Request, exc: SQLAlchemyError):
        req_id = getattr(request.state, "request_id", None)
        logger.error(
            "Database error during request",
            extra={"ctx": {"path": request.url.path, "request_id": req_id, "error_type": type(exc).__name__}},
        )
        return JSONResponse(
            status_code=503,
            content={"detail": "Database operation failed.", "error": "database_error", "request_id": req_id},
        )

    @app.exception_handler(Exception)
    async def _unhandled_exception_handler(request: Request, exc: Exception):
        req_id = getattr(request.state, "request_id", None)
        logger.error(
            "Unhandled server exception",
            extra={"ctx": {"path": request.url.path, "request_id": req_id, "error_type": type(exc).__name__}},
        )
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error.", "error": "internal_error", "request_id": req_id},
        )

    app.include_router(health_router)
    app.include_router(ingest_router)
    app.include_router(calls_router)
    app.include_router(analytics_router)
    app.include_router(policies_router)
    app.include_router(benchmarks_router)

    static_dir = Path("static")
    if not (static_dir / "index.html").exists():
        static_dir = Path("frontend/dist")
    if (static_dir / "index.html").exists():
        assets_dir = static_dir / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="static-assets")

        @app.get("/", include_in_schema=False)
        async def _serve_spa_root():
            return FileResponse(static_dir / "index.html")

    return app


app = create_app()
