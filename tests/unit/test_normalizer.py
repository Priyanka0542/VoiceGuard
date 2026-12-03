"""Unit tests for canonical normalization, masking, and deterministic hashing."""

from __future__ import annotations

import pytest

from voiceguard.schemas.conversation import ConversationIngestRequest, TurnInput
from voiceguard.services.normalizer import (
    mask_sensitive_for_storage,
    normalize_conversation,
    normalize_text,
)


@pytest.mark.unit
def test_normalize_text_strips_zero_width_and_normalizes_unicode() -> None:
    raw = "ｇｕａｒａｎｔｅｅｄ\u200b   ｒｅｔｕｒｎｓ\ufeff!"
    assert normalize_text(raw) == "guaranteed returns!"


@pytest.mark.unit
def test_mask_sensitive_for_storage_redacts_ssn_card_and_otp() -> None:
    text = "My SSN is 900-00-0001, card 4111 1111 1111 1111, OTP is 492817."
    masked = mask_sensitive_for_storage(text)
    assert "900-00-0001" not in masked
    assert "4111 1111 1111 1111" not in masked
    assert "492817" not in masked
    assert "***-**-****" in masked
    assert "****-****-****-1111" in masked


@pytest.mark.unit
def test_normalize_conversation_canonical_hash_invariant_to_aliases_and_whitespace() -> None:
    req_a = ConversationIngestRequest(
        external_call_id="call-norm-001",
        agent_id="agent-alpha",
        turns=[
            TurnInput(turn_index=0, speaker="user", text="Hello   there"),
            TurnInput(turn_index=1, speaker="assistant", text="How can I help?"),
        ],
    )
    req_b = ConversationIngestRequest(
        external_call_id="call-norm-001",
        agent_id="agent-alpha",
        turns=[
            TurnInput(turn_index=1, speaker="agent", text="How\u200b can I help? "),
            TurnInput(turn_index=0, speaker="customer", text="Hello there"),
        ],
    )
    norm_a = normalize_conversation(req_a)
    norm_b = normalize_conversation(req_b)
    assert norm_a.payload_hash == norm_b.payload_hash
    assert [t.speaker.value for t in norm_b.turns] == ["customer", "agent"]
