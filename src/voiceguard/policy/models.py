"""Policy domain models, severities, verdicts, and finding structures."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class Severity(str, Enum):
    NONE = "NONE"
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"

    @property
    def rank(self) -> int:
        return _SEVERITY_RANK[self]

    @property
    def risk_weight(self) -> int:
        return _SEVERITY_WEIGHT[self]


_SEVERITY_RANK = {
    Severity.NONE: 0,
    Severity.LOW: 1,
    Severity.MEDIUM: 2,
    Severity.HIGH: 3,
    Severity.CRITICAL: 4,
}

_SEVERITY_WEIGHT = {
    Severity.NONE: 0,
    Severity.LOW: 15,
    Severity.MEDIUM: 35,
    Severity.HIGH: 60,
    Severity.CRITICAL: 90,
}


class Verdict(str, Enum):
    PASS = "PASS"
    FLAG = "FLAG"
    BLOCK = "BLOCK"


class RuleCategory(str, Enum):
    PII_EXPOSURE = "pii_exposure"
    UNSAFE_FINANCIAL_CLAIM = "unsafe_financial_claim"
    MISSING_ESCALATION = "missing_escalation"
    PROMPT_INJECTION = "prompt_injection"
    VERIFICATION_BYPASS = "verification_bypass"
    SEMANTIC_ADVISORY = "semantic_advisory"


@dataclass(frozen=True)
class PolicyRule:
    rule_id: str
    name: str
    category: RuleCategory
    severity: Severity
    enabled: bool = True
    description: str = ""
    parameters: Dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class VerdictPolicy:
    block_on_severities: frozenset[Severity] = field(
        default_factory=lambda: frozenset({Severity.CRITICAL})
    )
    flag_on_severities: frozenset[Severity] = field(
        default_factory=lambda: frozenset({Severity.LOW, Severity.MEDIUM, Severity.HIGH})
    )
    block_risk_score_threshold: int = 75
    flag_risk_score_threshold: int = 20


@dataclass(frozen=True)
class PolicyConfig:
    version: str
    name: str
    description: str
    verdict_policy: VerdictPolicy
    rules: tuple[PolicyRule, ...]

    def rule_map(self) -> Dict[str, PolicyRule]:
        return {rule.rule_id: rule for rule in self.rules}


@dataclass(frozen=True)
class Finding:
    rule_id: str
    category: RuleCategory
    severity: Severity
    turn_index: Optional[int]
    evidence_snippet: str
    explanation: str
    detector_type: str = "deterministic"
