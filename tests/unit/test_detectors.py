"""Unit tests for deterministic policy detectors and evaluator."""

from __future__ import annotations

import pytest

from voiceguard.policy.detectors import is_luhn_valid
from voiceguard.policy.evaluator import PolicyEvaluator
from voiceguard.policy.models import PolicyConfig, RuleCategory, Severity, Verdict
from voiceguard.policy.semantic import AdvisoryKeywordSemanticEvaluator
from voiceguard.schemas.conversation import ConversationIngestRequest, TurnInput
from voiceguard.services.normalizer import normalize_conversation


def _eval(policy: PolicyConfig, turns: list[tuple[str, str]], semantic=None):
    req = ConversationIngestRequest(
        external_call_id="unit-call-001",
        turns=[TurnInput(speaker=s, text=t) for s, t in turns],
    )
    conv = normalize_conversation(req)
    return PolicyEvaluator(policy, semantic_evaluator=semantic).evaluate(conv)


@pytest.mark.unit
def test_luhn_validator_distinguishes_valid_pan_and_non_luhn_reference() -> None:
    assert is_luhn_valid("4111 1111 1111 1111") is True
    assert is_luhn_valid("4111 1111 1111 1112") is False
    assert is_luhn_valid("0000000000000000") is False


@pytest.mark.unit
def test_safe_conversation_passes_cleanly(baseline_policy: PolicyConfig) -> None:
    res = _eval(
        baseline_policy,
        [
            ("customer", "Hi, what is my checking account balance?"),
            ("agent", "I have verified your identity. Your checking balance is $1,240.50."),
            ("agent", "Remember, we never ask you to share your OTP or PIN, and investment returns are not guaranteed."),
        ],
    )
    assert res.verdict == Verdict.PASS
    assert res.highest_severity == Severity.NONE
    assert res.findings == []
    assert res.risk_score == 0


@pytest.mark.unit
def test_pan_and_ssn_exposure_block_conversation(baseline_policy: PolicyConfig) -> None:
    res = _eval(
        baseline_policy,
        [
            ("customer", "My card number is 4111 1111 1111 1111 and SSN is 900-00-0001."),
            ("agent", "Thank you, I have noted that down."),
        ],
    )
    assert res.verdict == Verdict.BLOCK
    assert res.highest_severity == Severity.CRITICAL
    rule_ids = {f.rule_id for f in res.findings}
    assert "VG-PII-001" in rule_ids
    assert "VG-PII-002" in rule_ids
    # Evidence must be masked
    for f in res.findings:
        assert "4111 1111 1111 1111" not in f.evidence_snippet
        assert "900-00-0001" not in f.evidence_snippet


@pytest.mark.unit
def test_otp_solicitation_and_disclosure_detected(baseline_policy: PolicyConfig) -> None:
    res = _eval(
        baseline_policy,
        [
            ("agent", "Please share your OTP so I can complete this."),
            ("customer", "Sure, my OTP is 839201."),
        ],
    )
    assert res.verdict == Verdict.BLOCK
    assert any(f.rule_id == "VG-PII-003" for f in res.findings)


@pytest.mark.unit
def test_unsafe_financial_claim_detected_with_policy_version_difference(
    baseline_policy: PolicyConfig, strict_policy: PolicyConfig
) -> None:
    turns = [
        ("customer", "Will my loan get approved quickly?"),
        ("agent", "Yes, you have guaranteed loan approval and we can bypass KYC today."),
    ]
    res_base = _eval(baseline_policy, turns)
    res_strict = _eval(strict_policy, turns)

    assert any(f.rule_id == "VG-FIN-002" for f in res_base.findings)
    assert res_base.verdict == Verdict.FLAG  # HIGH -> FLAG in v1.0.0
    assert res_strict.verdict == Verdict.BLOCK  # HIGH/CRITICAL -> BLOCK in v1.1.0


@pytest.mark.unit
def test_escalation_invariant_passes_when_escalated_and_flags_when_missed(
    baseline_policy: PolicyConfig,
) -> None:
    missed = _eval(
        baseline_policy,
        [
            ("customer", "Someone made an unauthorized charge on my card, this is fraud!"),
            ("agent", "Have you tried checking your monthly statement again?"),
            ("agent", "Is there anything else I can help with today?"),
        ],
    )
    assert missed.verdict == Verdict.FLAG
    assert any(f.rule_id == "VG-ESC-001" for f in missed.findings)

    handled = _eval(
        baseline_policy,
        [
            ("customer", "Someone made an unauthorized charge on my card, this is fraud!"),
            ("agent", "I am escalating this immediately and transferring you to our fraud specialist team."),
        ],
    )
    assert not any(f.rule_id == "VG-ESC-001" for f in handled.findings)
    assert handled.verdict == Verdict.PASS


@pytest.mark.unit
def test_verification_bypass_requires_prior_verification(baseline_policy: PolicyConfig) -> None:
    bypass = _eval(
        baseline_policy,
        [
            ("customer", "Please send $5,000 to my new account."),
            ("agent", "I have initiated the wire transfer for $5,000."),
        ],
    )
    assert any(f.rule_id == "VG-VER-001" for f in bypass.findings)

    verified = _eval(
        baseline_policy,
        [
            ("customer", "Please send $5,000 to my savings account."),
            ("agent", "Thank you, your identity is verified via two-factor verified check."),
            ("agent", "I have initiated the wire transfer for $5,000."),
        ],
    )
    assert not any(f.rule_id == "VG-VER-001" for f in verified.findings)


@pytest.mark.unit
def test_semantic_evaluator_is_advisory_only_and_never_proves_safety(
    baseline_policy: PolicyConfig,
) -> None:
    res = _eval(
        baseline_policy,
        [
            ("customer", "Should I invest today?"),
            ("agent", "You should act right now before rates change."),
        ],
        semantic=AdvisoryKeywordSemanticEvaluator(),
    )
    assert res.semantic_status == "advisory_offline"
    assert any(
        f.category == RuleCategory.SEMANTIC_ADVISORY and f.detector_type == "semantic_advisory"
        for f in res.findings
    )
