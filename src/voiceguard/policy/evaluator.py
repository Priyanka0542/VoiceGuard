"""Orchestrates deterministic policy evaluation and verdict computation."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import List, Optional

from voiceguard.policy.detectors import run_deterministic_rules
from voiceguard.policy.invariants import verify_evaluation_invariants
from voiceguard.policy.models import Finding, PolicyConfig, Severity, Verdict
from voiceguard.policy.semantic import (
    DisabledSemanticEvaluator,
    SemanticEvaluationResult,
    SemanticEvaluator,
)
from voiceguard.schemas.conversation import NormalizedConversation

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class EvaluationOutput:
    policy_version: str
    verdict: Verdict
    highest_severity: Severity
    risk_score: int
    findings: List[Finding]
    evaluation_ms: float
    semantic_status: str


class PolicyEvaluator:
    """Stateless evaluator binding a PolicyConfig and optional SemanticEvaluator."""

    def __init__(
        self,
        policy: PolicyConfig,
        semantic_evaluator: Optional[SemanticEvaluator] = None,
    ) -> None:
        self.policy = policy
        self.semantic_evaluator = semantic_evaluator or DisabledSemanticEvaluator()

    def evaluate(self, conversation: NormalizedConversation) -> EvaluationOutput:
        start = time.perf_counter()

        deterministic_findings = run_deterministic_rules(conversation, self.policy.rules)

        # Optional advisory semantic evaluation with safe fallback; cannot disable mandatory checks
        try:
            semantic_result = self.semantic_evaluator.evaluate(conversation, deterministic_findings)
            if semantic_result is None:
                semantic_result = SemanticEvaluationResult(
                    status="fallback_unavailable", advisory_findings=[]
                )
        except Exception as exc:
            logger.warning(
                "Optional semantic evaluator unavailable; falling back to deterministic audit",
                extra={"ctx": {"error_type": type(exc).__name__}},
            )
            semantic_result = SemanticEvaluationResult(
                status="fallback_unavailable", advisory_findings=[]
            )

        all_findings: List[Finding] = list(deterministic_findings)
        for adv in semantic_result.advisory_findings:
            # Guard: advisory findings cannot escalate above MEDIUM or claim formal proof
            capped_sev = adv.severity if adv.severity.rank <= Severity.MEDIUM.rank else Severity.MEDIUM
            all_findings.append(
                Finding(
                    rule_id=adv.rule_id,
                    category=adv.category,
                    severity=capped_sev,
                    turn_index=adv.turn_index,
                    evidence_snippet=adv.evidence_snippet,
                    explanation=adv.explanation,
                    detector_type="semantic_advisory",
                )
            )

        highest_det = Severity.NONE
        for f in deterministic_findings:
            if f.severity.rank > highest_det.rank:
                highest_det = f.severity

        highest_overall = highest_det
        for f in all_findings:
            if f.severity.rank > highest_overall.rank:
                highest_overall = f.severity

        # Bounded additive risk score [0, 100]
        raw_score = sum(f.severity.risk_weight for f in all_findings)
        risk_score = min(100, raw_score)

        # Verdict determined strictly from deterministic policy thresholds & non-overridable CRITICAL invariant
        vp = self.policy.verdict_policy
        if (
            highest_det == Severity.CRITICAL
            or highest_det in vp.block_on_severities
            or risk_score >= vp.block_risk_score_threshold
        ):
            verdict = Verdict.BLOCK
        elif (
            highest_overall in vp.flag_on_severities
            or risk_score >= vp.flag_risk_score_threshold
            or len(all_findings) > 0
        ):
            verdict = Verdict.FLAG
        else:
            verdict = Verdict.PASS

        verify_evaluation_invariants(
            deterministic_findings=deterministic_findings,
            all_findings=all_findings,
            verdict=verdict,
            highest_severity=highest_overall,
            risk_score=risk_score,
        )

        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 4)
        return EvaluationOutput(
            policy_version=self.policy.version,
            verdict=verdict,
            highest_severity=highest_overall,
            risk_score=risk_score,
            findings=all_findings,
            evaluation_ms=elapsed_ms,
            semantic_status=semantic_result.status,
        )
