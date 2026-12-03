"""Deterministic conversation normalization, canonical hashing, and PII masking."""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from typing import List, Tuple

from voiceguard.schemas.conversation import (
    ConversationIngestRequest,
    NormalizedConversation,
    NormalizedTurn,
    SpeakerRole,
)

# Zero-width, soft-hyphen, and formatting characters commonly used in obfuscation attacks
_INVISIBLE_CHARS_RE = re.compile(
    r"[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff\u00ad\u034f\u061c\u180e]"
)
_WHITESPACE_RE = re.compile(r"\s+")

# Storage/display masking patterns (applied after detection or for safe persistence)
_SSN_MASK_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_CARD_MASK_RE = re.compile(r"\b(?:\d[ .-]*?){13,19}\b")
_OTP_PIN_MASK_RE = re.compile(
    r"(?i)\b(otp|pin|cvv|cvc|passcode|security\s+code)\s*(is|:|=)?\s*(\d{3,8})\b"
)


def normalize_text(raw: str) -> str:
    """Normalize text via NFKC, strip invisible obfuscation chars, and collapse whitespace."""
    nfkc = unicodedata.normalize("NFKC", raw)
    no_invisible = _INVISIBLE_CHARS_RE.sub("", nfkc)
    # Remove non-printable control characters while preserving standard spaces
    cleaned = "".join(
        ch if (ch == " " or ch == "\n" or ch == "\t" or unicodedata.category(ch)[0] != "C") else ""
        for ch in no_invisible
    )
    return _WHITESPACE_RE.sub(" ", cleaned).strip()


def mask_sensitive_for_storage(text: str) -> str:
    """Mask SSNs, payment card numbers, and OTP/PIN/CVV secrets for safe storage and UI display."""
    masked = _SSN_MASK_RE.sub("***-**-****", text)

    def _mask_card(match: re.Match[str]) -> str:
        digits = re.sub(r"\D", "", match.group(0))
        if len(digits) < 13 or len(digits) > 19:
            return match.group(0)
        return f"****-****-****-{digits[-4:]}"

    masked = _CARD_MASK_RE.sub(_mask_card, masked)
    masked = _OTP_PIN_MASK_RE.sub(lambda m: f"{m.group(1)} [REDACTED]", masked)
    return masked


def normalize_conversation(payload: ConversationIngestRequest) -> NormalizedConversation:
    """Produce canonical NormalizedConversation with deterministic ordering and SHA-256 hash."""
    indexed_turns: List[Tuple[int, int, str, str, str, int]] = []
    for pos, turn in enumerate(payload.turns):
        t_idx = turn.turn_index if turn.turn_index is not None else pos
        event_id = turn.event_id or f"{payload.external_call_id}:turn:{t_idx}"
        norm = normalize_text(turn.text)
        masked = mask_sensitive_for_storage(norm)
        indexed_turns.append(
            (t_idx, turn.timestamp_offset_ms, event_id, turn.speaker, masked, norm)
        )

    indexed_turns.sort(key=lambda item: (item[0], item[1]))

    normalized_turns: List[NormalizedTurn] = []
    for canonical_idx, (_, ts_ms, event_id, speaker, masked, norm) in enumerate(indexed_turns):
        normalized_turns.append(
            NormalizedTurn(
                turn_index=canonical_idx,
                event_id=event_id,
                speaker=SpeakerRole(speaker),
                original_text_masked=masked,
                normalized_text=norm,
                timestamp_offset_ms=ts_ms,
            )
        )

    if payload.ended_at is not None:
        duration_seconds = max(0.0, (payload.ended_at - payload.started_at).total_seconds())
    elif normalized_turns:
        duration_seconds = round(max(t.timestamp_offset_ms for t in normalized_turns) / 1000.0, 2)
    else:
        duration_seconds = 0.0

    canonical_digest_obj = {
        "external_call_id": payload.external_call_id,
        "agent_id": payload.agent_id.strip(),
        "channel": payload.channel.strip().lower(),
        "turns": [
            {
                "turn_index": t.turn_index,
                "event_id": t.event_id,
                "speaker": t.speaker.value,
                "text": t.normalized_text,
            }
            for t in normalized_turns
        ],
    }
    digest = hashlib.sha256(
        json.dumps(canonical_digest_obj, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()

    safe_metadata = {
        str(k)[:64]: (mask_sensitive_for_storage(str(v)[:256]) if isinstance(v, str) else v)
        for k, v in payload.metadata.items()
    }

    return NormalizedConversation(
        external_call_id=payload.external_call_id,
        agent_id=payload.agent_id.strip(),
        channel=payload.channel.strip().lower(),
        started_at=payload.started_at,
        ended_at=payload.ended_at,
        duration_seconds=duration_seconds,
        turns=normalized_turns,
        payload_hash=digest,
        metadata=safe_metadata,
    )
