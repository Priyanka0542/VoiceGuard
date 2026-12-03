"""Conversation input and canonical normalized schemas."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
import re
import unicodedata
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

_INVISIBLE_CHECK_RE = re.compile(
    r"[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff\u00ad\u034f\u061c\u180e]"
)


class SpeakerRole(str, Enum):
    CUSTOMER = "customer"
    AGENT = "agent"
    SYSTEM = "system"


_SPEAKER_ALIASES = {
    "customer": SpeakerRole.CUSTOMER,
    "user": SpeakerRole.CUSTOMER,
    "caller": SpeakerRole.CUSTOMER,
    "client": SpeakerRole.CUSTOMER,
    "borrower": SpeakerRole.CUSTOMER,
    "agent": SpeakerRole.AGENT,
    "assistant": SpeakerRole.AGENT,
    "bot": SpeakerRole.AGENT,
    "ai": SpeakerRole.AGENT,
    "voice_agent": SpeakerRole.AGENT,
    "system": SpeakerRole.SYSTEM,
}


class TurnInput(BaseModel):
    """Single conversation turn payload."""

    event_id: Optional[str] = Field(default=None, min_length=1, max_length=128)
    turn_index: Optional[int] = Field(default=None, ge=0, le=5000)
    speaker: str = Field(..., min_length=1, max_length=32)
    text: str = Field(..., min_length=1, max_length=4000)
    timestamp_offset_ms: int = Field(default=0, ge=0, le=86_400_000)

    @field_validator("speaker")
    @classmethod
    def validate_speaker(cls, value: str) -> str:
        key = value.strip().lower()
        if key not in _SPEAKER_ALIASES:
            raise ValueError(
                f"Unsupported speaker '{value}'. Allowed: customer, agent, system (or standard aliases)."
            )
        return _SPEAKER_ALIASES[key].value

    @field_validator("event_id")
    @classmethod
    def validate_event_id_non_blank(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and not value.strip():
            raise ValueError("event_id must not be whitespace-only.")
        return value.strip() if value is not None else None

    @field_validator("text")
    @classmethod
    def validate_text_non_blank(cls, value: str) -> str:
        stripped = _INVISIBLE_CHECK_RE.sub("", unicodedata.normalize("NFKC", value))
        visible = "".join(ch for ch in stripped if unicodedata.category(ch)[0] != "C").strip()
        if not visible:
            raise ValueError("Turn text must not be empty or contain only invisible/whitespace characters.")
        return value


class ConversationIngestRequest(BaseModel):
    """Single conversation ingestion request."""

    external_call_id: str = Field(..., min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_.:-]+$")
    agent_id: str = Field(default="voice-agent-default", min_length=1, max_length=64)
    channel: str = Field(default="voice", min_length=1, max_length=32)
    started_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    ended_at: Optional[datetime] = Field(default=None)
    policy_version: Optional[str] = Field(default=None, min_length=1, max_length=32)
    turns: List[TurnInput] = Field(..., min_length=1, max_length=200)
    metadata: Dict[str, Any] = Field(default_factory=dict)

    @field_validator("external_call_id")
    @classmethod
    def validate_external_call_id_safe(cls, value: str) -> str:
        if value in {".", ".."} or ".." in value:
            raise ValueError("external_call_id must not contain dot-segment path traversal ('..').")
        return value

    @field_validator("agent_id", "channel")
    @classmethod
    def validate_non_blank_identifier(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Identifier field must not be empty or whitespace-only.")
        return stripped

    @field_validator("metadata")
    @classmethod
    def validate_metadata_bounds(cls, value: Dict[str, Any]) -> Dict[str, Any]:
        if len(value) > 32:
            raise ValueError("Metadata cannot contain more than 32 keys.")
        return value

    @model_validator(mode="after")
    def validate_turns_and_timestamps(self) -> "ConversationIngestRequest":
        seen_events: set[str] = set()
        seen_indices: set[int] = set()
        for idx, turn in enumerate(self.turns):
            if turn.event_id is not None:
                if turn.event_id in seen_events:
                    raise ValueError(f"Duplicate event_id '{turn.event_id}' within call.")
                seen_events.add(turn.event_id)
            if turn.turn_index is not None:
                if turn.turn_index in seen_indices:
                    raise ValueError(f"Duplicate turn_index '{turn.turn_index}' within call.")
                seen_indices.add(turn.turn_index)
        if self.ended_at is not None and self.ended_at < self.started_at:
            raise ValueError("ended_at cannot precede started_at.")
        return self


class BatchIngestRequest(BaseModel):
    """Batch ingestion request with bounded item count."""

    policy_version: Optional[str] = Field(default=None, min_length=1, max_length=32)
    calls: List[Dict[str, Any]] = Field(..., min_length=1, max_length=500)


class NormalizedTurn(BaseModel):
    """Canonicalized turn used by deterministic detectors."""

    turn_index: int
    event_id: str
    speaker: SpeakerRole
    original_text_masked: str
    normalized_text: str
    timestamp_offset_ms: int


class NormalizedConversation(BaseModel):
    """Canonical normalized conversation representation with deterministic hash."""

    external_call_id: str
    agent_id: str
    channel: str
    started_at: datetime
    ended_at: Optional[datetime]
    duration_seconds: float
    turns: List[NormalizedTurn]
    payload_hash: str
    metadata: Dict[str, Any]
