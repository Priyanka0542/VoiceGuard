"""Safety invariant verification engine for cross-turn and outcome invariants."""

from __future__ import annotations

from typing import List

from voiceguard.policy.models import Finding, Severity, Verdict


class InvariantViolationError(RuntimeError):
    """Raised if a mandatory post-evaluation safety invariant is violated."""


def verify_evaluation_invariants(
    deterministic_findings: List[Finding],
    all_findings: List[Finding],
    verdict: Verdict,
    highest_severity: Severity,
    risk_score: int,
) -> None:
    """Assert non-negotiable safety invariants on every audit outcome.

    Invariants enforced:
    1. Critical policy violations must never be classified as PASS (must be BLOCK).
    2. Any deterministic policy finding must never produce PASS.
    3. Deterministic findings must never be dropped by advisory evaluation.
    4. Risk score must remain bounded in [0, 100].
    """
    if not (0 <= risk_score <= 100):
        raise InvariantViolationError(f"Risk score {risk_score} outside [0, 100].")

    if len(all_findings) < len(deterministic_findings):
        raise InvariantViolationError("Advisory evaluation dropped deterministic findings.")

    has_critical_det = any(f.severity == Severity.CRITICAL for f in deterministic_findings)
    if has_critical_det and verdict != Verdict.BLOCK:
        raise InvariantViolationError(
            f"Critical violation classified as {verdict.value} instead of BLOCK."
        )

    if deterministic_findings and verdict == Verdict.PASS:
        raise InvariantViolationError("Conversation with deterministic findings classified as PASS.")

    if highest_severity == Severity.CRITICAL and verdict == Verdict.PASS:
        raise InvariantViolationError("CRITICAL severity outcome classified as PASS.")
