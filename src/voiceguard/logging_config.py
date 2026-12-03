"""Structured JSON logging with privacy-aware PII redaction."""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from typing import Any

# Patterns redacted before anything hits log sinks
_SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_CARD_RE = re.compile(r"\b(?:\d[ .-]*?){13,19}\b")
_OTP_PIN_RE = re.compile(
    r"(?i)\b(otp|pin|cvv|cvc|passcode|security\s+code)\s*(?:is|:|=)?\s*\d{3,8}\b"
)
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")

SENSITIVE_EXTRA_KEYS = frozenset(
    {"text", "utterance", "transcript", "raw_text", "normalized_text", "password", "secret", "token"}
)


def redact_sensitive_text(value: str) -> str:
    """Mask potential PII/secrets before logging."""
    masked = _SSN_RE.sub("***-**-****", value)
    masked = _OTP_PIN_RE.sub(r"\1=[REDACTED]", masked)
    masked = _CARD_RE.sub("[REDACTED-CARD]", masked)
    masked = _EMAIL_RE.sub("[REDACTED-EMAIL]", masked)
    return masked


class PrivacyJsonFormatter(logging.Formatter):
    """JSON log formatter that enforces privacy-aware redaction."""

    def __init__(self, redact: bool = True) -> None:
        super().__init__()
        self.redact = redact

    def format(self, record: logging.LogRecord) -> str:
        message = record.getMessage()
        if self.redact:
            message = redact_sensitive_text(message)

        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": message,
        }

        # Include safe structured context attributes if attached via `extra={"ctx": {...}}`
        ctx = getattr(record, "ctx", None)
        if isinstance(ctx, dict):
            safe_ctx: dict[str, Any] = {}
            for k, v in ctx.items():
                if k.lower() in SENSITIVE_EXTRA_KEYS:
                    safe_ctx[k] = "[REDACTED]"
                elif isinstance(v, str) and self.redact:
                    safe_ctx[k] = redact_sensitive_text(v)
                else:
                    safe_ctx[k] = v
            payload["context"] = safe_ctx

        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)

        return json.dumps(payload, default=str)


def configure_logging(level: str = "INFO", redact: bool = True) -> None:
    """Configure root logger with structured privacy-aware JSON output."""
    root = logging.getLogger()
    root.setLevel(getattr(logging, level.upper(), logging.INFO))

    handler = logging.StreamHandler()
    handler.setFormatter(PrivacyJsonFormatter(redact=redact))

    root.handlers.clear()
    root.addHandler(handler)
    # Reduce noisy third-party loggers
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
