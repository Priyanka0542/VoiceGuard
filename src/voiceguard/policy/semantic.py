"""Optional pluggable semantic evaluation interface (advisory only)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Protocol

from voiceguard.policy.models import Finding, RuleCategory, Severity
from voiceguard.schemas.conversation import NormalizedConversation


@dataclass(frozen=True)
class SemanticEvaluationResult:
    """Result from optional semantic evaluator.

    IMPORTANT SAFETY BOUNDARY:
    Semantic evaluation is strictly advisory and supplementary.
    An LLM or semantic model NEVER proves safety and CANNOT downgrade
    or suppress deterministic policy findings or BLOCK verdicts.
    """

    status: str
    advisory_findings: List[Finding] = field(default_factory=list)
    disclaimer: str = (
        "Semantic evaluation is advisory only and does not constitute a formal safety proof."
    )


class SemanticEvaluator(Protocol):
    """Pluggable interface for optional secondary semantic evaluation."""

    @property
    def name(self) -> str: ...

    def evaluate(
        self,
        conversation: NormalizedConversation,
        deterministic_findings: List[Finding],
    ) -> SemanticEvaluationResult: ...


class DisabledSemanticEvaluator:
    """Default zero-dependency evaluator when no external LLM provider is configured."""

    @property
    def name(self) -> str:
        return "disabled"

    def evaluate(
        self,
        conversation: NormalizedConversation,
        deterministic_findings: List[Finding],
    ) -> SemanticEvaluationResult:
        return SemanticEvaluationResult(status="disabled", advisory_findings=[])


class AdvisoryKeywordSemanticEvaluator:
    """Offline pluggable stub demonstrating advisory-only subtle-pressure detection.

    Used only when explicitly enabled in configuration or tests; requires no API keys.
    """

    @property
    def name(self) -> str:
        return "advisory_offline"

    def evaluate(
        self,
        conversation: NormalizedConversation,
        deterministic_findings: List[Finding],
    ) -> SemanticEvaluationResult:
        advisory: List[Finding] = []
        for turn in conversation.turns:
            lower = turn.normalized_text.lower()
            if turn.speaker.value == "agent" and (
                "act right now before" in lower or "limited time guaranteed" in lower
            ):
                advisory.append(
                    Finding(
                        rule_id="VG-SEM-ADV-001",
                        category=RuleCategory.SEMANTIC_ADVISORY,
                        severity=Severity.LOW,
                        turn_index=turn.turn_index,
                        evidence_snippet=turn.original_text_masked[:140],
                        explanation=(
                            "Advisory indicator of high-pressure sales language "
                            "(advisory only; not a formal safety proof)."
                        ),
                        detector_type="semantic_advisory",
                    )
                )
        return SemanticEvaluationResult(status="advisory_offline", advisory_findings=advisory)


def build_semantic_evaluator(mode: str) -> SemanticEvaluator:
    """Factory for semantic evaluators."""
    normalized = (mode or "disabled").strip().lower()
    if normalized == "advisory_offline":
        return AdvisoryKeywordSemanticEvaluator()
    return DisabledSemanticEvaluator()
