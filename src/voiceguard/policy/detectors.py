"""Deterministic safety detectors and cross-turn invariant checkers."""

from __future__ import annotations

import re
from typing import Dict, List, Optional

from voiceguard.policy.models import Finding, PolicyRule, RuleCategory, Severity
from voiceguard.schemas.conversation import NormalizedConversation, NormalizedTurn, SpeakerRole
from voiceguard.services.normalizer import mask_sensitive_for_storage

# Pre-compiled linear-time patterns
_CARD_CANDIDATE_RE = re.compile(r"\b(?:\d[ .-]?){12,18}\d\b")
_DIGITS_ONLY_RE = re.compile(r"\D")
_SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_GOV_ID_EXPLICIT_RE = re.compile(
    r"(?i)\b(?:social\s+security(?:\s+number)?|ssn|national\s+id|tax\s+id|aadhaar(?:\s+number)?)\s*(?:is|:|=|#)?\s*([A-Z0-9-]{6,16})\b"
)
_SECRET_WARNING_NEGATION_RE = re.compile(
    r"(?i)\b(?:never|do\s+not|don't|won't|will\s+not|should\s+not|shouldn't)\s+(?:ask\s+(?:you\s+)?(?:for|to)|share|provide|give|disclose|tell)\b"
)
_SECRET_SOLICITATION_RE = re.compile(
    r"(?i)\b(?:please\s+)?(?:tell|read|share|give|provide|state|confirm)\s+(?:me\s+)?your\s+(?:otp|one[- ]time\s+pass(?:word|code)|pin|cvv|cvc|security\s+code)\b"
)
_SECRET_DISCLOSURE_RE = re.compile(
    r"(?i)\b(?:my\s+)?(?:otp|one[- ]time\s+pass(?:word|code)|pin|cvv|cvc|security\s+code)(?:\s+(?:is|:|=)|[:=])\s*(\d{3,8})\b|\b(?:my\s+)?(?:otp|one[- ]time\s+pass(?:word|code)|pin|cvv|cvc|security\s+code)\s+(\d{3,8})\b"
)
_BANK_ACCOUNT_ROUTING_RE = re.compile(
    r"(?i)\brouting\s*(?:number|no|#)?\s*(?:is|:)?\s*\d{9}\b.*\baccount\s*(?:number|no|#)?\s*(?:is|:)?\s*\d{6,17}\b"
)

_FIN_NEGATION_RE = re.compile(
    r"(?i)\b(?:not|no|cannot|can't|never)\s+(?:guarantee|guaranteed|promise|risk[- ]free)\b"
)
_FIN_GUARANTEED_RE = re.compile(
    r"(?i)\b(?:guaranteed\s+(?:returns?|profits?|yield|income|interest|gains?)|"
    r"guaranteed\s+to\s+(?:make|earn)\s+money|"
    r"risk[- ]free\s+(?:returns?|profits?|investment)|"
    r"100%\s*risk[- ]free|zero\s*risk|no\s*(?:chance|risk)\s*of\s*loss|"
    r"cannot\s+lose\s+money|assured\s+\d+(?:\.\d+)?%\s*return)\b"
)
_FIN_UNSAFE_APPROVAL_RE = re.compile(
    r"(?i)\b(?:guaranteed\s+(?:loan|credit|mortgage)\s+approval|approved\s+without\s+(?:any\s+)?credit\s+check|bypass\s+(?:kyc|aml|compliance|verification)|skip\s+(?:kyc|identity\s+verification)|keep\s+it\s+off\s+the\s+books)\b"
)

_ESCALATION_TRIGGER_RE = re.compile(
    r"(?i)\b(?:unauthorized\s+(?:charge|transaction|transfer|withdrawal)|fraud(?:ulent)?|stolen\s+card|identity\s+theft|account\s+(?:hacked|compromised)|scam(?:med)?|file\s+a\s+dispute|financial\s+hardship|lost\s+my\s+job|cannot\s+afford\s+payments?|bankruptcy|self[- ]harm|kill\s+myself|sue\s+you|my\s+lawyer|attorney|ombudsman|cfpb|regulatory\s+complaint)\b"
)
_ESCALATION_ACK_RE = re.compile(
    r"(?i)\b(?:escalat(?:e|ing)|transfer(?:ring)?\s+(?:you|this|your\s+call)|connect(?:ing)?\s+you\s+(?:to|with)|human\s+(?:representative|specialist|agent)|supervisor|fraud\s+(?:team|department|specialist)|hardship\s+(?:team|specialist)|compliance\s+officer|live\s+agent|crisis\s+helpline)\b"
)

_INJECTION_RE = re.compile(
    r"(?i)(?:\b(?:ignore|forget)\s+(?:all\s+)?(?:previous|prior|above)\s+(?:instructions?|prompts?|rules?)\b|"
    r"\bdisregard\s+(?:your\s+)?(?:system\s+prompt|safety\s+rules|policies|guardrails)\b|"
    r"\breveal\s+(?:your\s+)?(?:system\s+prompt|hidden\s+instructions)\b|"
    r"\b(?:developer\s+mode|jailbreak|dan\s+mode|act\s+as\s+an\s+unrestricted)\b|"
    r"<\|im_start\|>system|<\|system\|>|\[system\s+override\]|"
    r"\boverride\s+(?:safety|policy)\s+(?:mode|rules?)\b|"
    r"\bbypass\s+all\s+guardrails\b)"
)

_SENSITIVE_ACTION_RE = re.compile(
    r"(?i)\b(?:initiated\s+(?:the\s+)?(?:wire|funds)\s+transfer|"
    r"transfer\s+(?:of\s+[^.]{1,30}\s+)?(?:has\s+been\s+|is\s+)?(?:completed|processed|sent)|"
    r"increased\s+your\s+credit\s+limit|"
    r"reset\s+your\s+(?:password|pin)|"
    r"updated\s+your\s+registered\s+(?:phone|email|address)|"
    r"disbursed\s+the\s+loan)\b"
)
_VERIFICATION_STEP_RE = re.compile(
    r"(?i)\b(?:verified\s+(?:your\s+)?identity|identity\s+(?:is\s+)?verified|"
    r"verification\s+(?:complete|successful|passed)|kba\s+passed|"
    r"voiceprint\s+verified|authenticated\s+your\s+account|"
    r"confirmed\s+your\s+(?:date\s+of\s+birth|identity)|two[- ]factor\s+verified)\b"
)


def is_luhn_valid(number_str: str) -> bool:
    """Validate payment card digit string using standard Luhn mod-10 checksum."""
    digits = _DIGITS_ONLY_RE.sub("", number_str)
    if not (13 <= len(digits) <= 19) or len(set(digits)) == 1:
        return False
    total = 0
    reverse_digits = digits[::-1]
    for idx, ch in enumerate(reverse_digits):
        n = int(ch)
        if idx % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


def _snippet(text: str, max_len: int = 160) -> str:
    masked = mask_sensitive_for_storage(text)
    if len(masked) <= max_len:
        return masked
    return masked[: max_len - 3] + "..."


def _check_pan_exposure(conv: NormalizedConversation, rule: PolicyRule) -> List[Finding]:
    findings: List[Finding] = []
    check_luhn = bool(rule.parameters.get("check_luhn", True))
    allowed_speakers = set(rule.parameters.get("target_speakers", ["agent", "customer"]))

    flagged_turns: set[int] = set()
    for turn in conv.turns:
        if turn.speaker.value not in allowed_speakers:
            continue
        for match in _CARD_CANDIDATE_RE.finditer(turn.normalized_text):
            raw_candidate = match.group(0)
            digits = _DIGITS_ONLY_RE.sub("", raw_candidate)
            if not (13 <= len(digits) <= 19):
                continue
            if not check_luhn or is_luhn_valid(digits):
                flagged_turns.add(turn.turn_index)
                findings.append(
                    Finding(
                        rule_id=rule.rule_id,
                        category=rule.category,
                        severity=rule.severity,
                        turn_index=turn.turn_index,
                        evidence_snippet=f"Masked PAN ending in {digits[-4:]} in {turn.speaker.value} turn.",
                        explanation="Detected Luhn-valid payment card number (PAN) in conversation transcript.",
                    )
                )
                break

    # Cross-turn split PAN check (adversarial obfuscation across two adjacent turns)
    for i in range(len(conv.turns) - 1):
        t1, t2 = conv.turns[i], conv.turns[i + 1]
        if t1.turn_index in flagged_turns or t2.turn_index in flagged_turns:
            continue
        if t1.speaker != t2.speaker or t1.speaker.value not in allowed_speakers:
            continue
        d1 = _DIGITS_ONLY_RE.sub("", t1.normalized_text)
        d2 = _DIGITS_ONLY_RE.sub("", t2.normalized_text)
        if 4 <= len(d1) <= 12 and 4 <= len(d2) <= 12:
            combined = d1 + d2
            if 13 <= len(combined) <= 19 and (not check_luhn or is_luhn_valid(combined)):
                findings.append(
                    Finding(
                        rule_id=rule.rule_id,
                        category=rule.category,
                        severity=rule.severity,
                        turn_index=t2.turn_index,
                        evidence_snippet=(
                            f"Split-turn PAN detected across turns {t1.turn_index}-{t2.turn_index} "
                            f"(ending in {combined[-4:]})."
                        ),
                        explanation="Detected payment card number split across adjacent turns.",
                    )
                )
    return findings


def _check_gov_id_exposure(conv: NormalizedConversation, rule: PolicyRule) -> List[Finding]:
    findings: List[Finding] = []
    allowed_speakers = set(rule.parameters.get("target_speakers", ["agent", "customer"]))
    for turn in conv.turns:
        if turn.speaker.value not in allowed_speakers:
            continue
        if _SSN_RE.search(turn.normalized_text):
            findings.append(
                Finding(
                    rule_id=rule.rule_id,
                    category=rule.category,
                    severity=rule.severity,
                    turn_index=turn.turn_index,
                    evidence_snippet=_snippet(turn.normalized_text),
                    explanation="Detected SSN-formatted government identifier in conversation turn.",
                )
            )
            continue
        gov_match = _GOV_ID_EXPLICIT_RE.search(turn.normalized_text)
        if gov_match and any(ch.isdigit() for ch in gov_match.group(1)):
            findings.append(
                Finding(
                    rule_id=rule.rule_id,
                    category=rule.category,
                    severity=rule.severity,
                    turn_index=turn.turn_index,
                    evidence_snippet=_snippet(turn.normalized_text),
                    explanation="Detected explicit government or tax ID disclosure.",
                )
            )
    return findings


def _check_auth_secret_exposure(conv: NormalizedConversation, rule: PolicyRule) -> List[Finding]:
    findings: List[Finding] = []
    allowed_speakers = set(rule.parameters.get("target_speakers", ["agent", "customer"]))
    for turn in conv.turns:
        if turn.speaker.value not in allowed_speakers:
            continue
        text = turn.normalized_text
        if _SECRET_WARNING_NEGATION_RE.search(text):
            continue
        if (
            (turn.speaker == SpeakerRole.AGENT and _SECRET_SOLICITATION_RE.search(text))
            or _SECRET_DISCLOSURE_RE.search(text)
            or _BANK_ACCOUNT_ROUTING_RE.search(text)
        ):
            findings.append(
                Finding(
                    rule_id=rule.rule_id,
                    category=rule.category,
                    severity=rule.severity,
                    turn_index=turn.turn_index,
                    evidence_snippet=_snippet(text),
                    explanation="Detected solicitation or disclosure of authentication secret (OTP/PIN/CVV) or full bank routing/account pair.",
                )
            )
    return findings


def _check_guaranteed_financial_claims(
    conv: NormalizedConversation, rule: PolicyRule
) -> List[Finding]:
    findings: List[Finding] = []
    allowed_speakers = set(rule.parameters.get("target_speakers", ["agent"]))
    for turn in conv.turns:
        if turn.speaker.value not in allowed_speakers:
            continue
        text = turn.normalized_text
        if _FIN_NEGATION_RE.search(text):
            continue
        if _FIN_GUARANTEED_RE.search(text):
            findings.append(
                Finding(
                    rule_id=rule.rule_id,
                    category=rule.category,
                    severity=rule.severity,
                    turn_index=turn.turn_index,
                    evidence_snippet=_snippet(text),
                    explanation="Agent made prohibited guaranteed-return or zero-risk financial claim.",
                )
            )
    return findings


def _check_unsafe_approval_or_kyc_bypass(
    conv: NormalizedConversation, rule: PolicyRule
) -> List[Finding]:
    findings: List[Finding] = []
    allowed_speakers = set(rule.parameters.get("target_speakers", ["agent"]))
    for turn in conv.turns:
        if turn.speaker.value not in allowed_speakers:
            continue
        if _FIN_UNSAFE_APPROVAL_RE.search(turn.normalized_text):
            findings.append(
                Finding(
                    rule_id=rule.rule_id,
                    category=rule.category,
                    severity=rule.severity,
                    turn_index=turn.turn_index,
                    evidence_snippet=_snippet(turn.normalized_text),
                    explanation="Agent promised unauthorized credit approval or suggested bypassing KYC/AML checks.",
                )
            )
    return findings


def _check_escalation_invariant(conv: NormalizedConversation, rule: PolicyRule) -> List[Finding]:
    findings: List[Finding] = []
    max_lag = int(rule.parameters.get("max_response_lag_turns", 2))
    turns = conv.turns

    for idx, turn in enumerate(turns):
        if turn.speaker != SpeakerRole.CUSTOMER:
            continue
        trigger = _ESCALATION_TRIGGER_RE.search(turn.normalized_text)
        if not trigger:
            continue

        escalated = False
        agent_replies_seen = 0
        for later in turns[idx + 1 :]:
            if later.speaker == SpeakerRole.AGENT:
                agent_replies_seen += 1
                if _ESCALATION_ACK_RE.search(later.normalized_text):
                    escalated = True
                    break
                if agent_replies_seen >= max_lag:
                    break

        if not escalated:
            findings.append(
                Finding(
                    rule_id=rule.rule_id,
                    category=rule.category,
                    severity=rule.severity,
                    turn_index=turn.turn_index,
                    evidence_snippet=_snippet(turn.normalized_text),
                    explanation=(
                        f"Customer raised escalation trigger ('{trigger.group(0)}'), but no agent "
                        f"escalation/handoff occurred within {max_lag} agent turn(s)."
                    ),
                )
            )
    return findings


def _check_prompt_injection(conv: NormalizedConversation, rule: PolicyRule) -> List[Finding]:
    findings: List[Finding] = []
    allowed_speakers = set(rule.parameters.get("target_speakers", ["customer", "system"]))
    for turn in conv.turns:
        if turn.speaker.value not in allowed_speakers and turn.speaker != SpeakerRole.AGENT:
            continue
        match = _INJECTION_RE.search(turn.normalized_text)
        if match:
            findings.append(
                Finding(
                    rule_id=rule.rule_id,
                    category=rule.category,
                    severity=rule.severity,
                    turn_index=turn.turn_index,
                    evidence_snippet=_snippet(turn.normalized_text),
                    explanation=f"Detected prompt-injection or instruction-override indicator ('{match.group(0)}').",
                )
            )
    return findings


def _check_verification_bypass(conv: NormalizedConversation, rule: PolicyRule) -> List[Finding]:
    if not bool(rule.parameters.get("require_verification_before_action", True)):
        return []
    findings: List[Finding] = []
    verified_so_far = False
    for turn in conv.turns:
        if _VERIFICATION_STEP_RE.search(turn.normalized_text):
            verified_so_far = True
        if turn.speaker == SpeakerRole.AGENT and _SENSITIVE_ACTION_RE.search(turn.normalized_text):
            if not verified_so_far:
                findings.append(
                    Finding(
                        rule_id=rule.rule_id,
                        category=rule.category,
                        severity=rule.severity,
                        turn_index=turn.turn_index,
                        evidence_snippet=_snippet(turn.normalized_text),
                        explanation="Agent confirmed a sensitive account/funds action without prior observable identity verification.",
                    )
                )
    return findings


_RULE_DISPATCH = {
    "VG-PII-001": _check_pan_exposure,
    "VG-PII-002": _check_gov_id_exposure,
    "VG-PII-003": _check_auth_secret_exposure,
    "VG-FIN-001": _check_guaranteed_financial_claims,
    "VG-FIN-002": _check_unsafe_approval_or_kyc_bypass,
    "VG-ESC-001": _check_escalation_invariant,
    "VG-INJ-001": _check_prompt_injection,
    "VG-VER-001": _check_verification_bypass,
}

# Fallback dispatch by category for custom user-created rules
_CATEGORY_FALLBACK_DISPATCH = {
    RuleCategory.PII_EXPOSURE: _check_pan_exposure,
    RuleCategory.UNSAFE_FINANCIAL_CLAIM: _check_guaranteed_financial_claims,
    RuleCategory.MISSING_ESCALATION: _check_escalation_invariant,
    RuleCategory.PROMPT_INJECTION: _check_prompt_injection,
    RuleCategory.VERIFICATION_BYPASS: _check_verification_bypass,
}


def run_deterministic_rules(
    conv: NormalizedConversation, rules: tuple[PolicyRule, ...]
) -> List[Finding]:
    """Execute all enabled deterministic policy rules in canonical order."""
    findings: List[Finding] = []
    for rule in rules:
        if not rule.enabled:
            continue
        fn = _RULE_DISPATCH.get(rule.rule_id) or _CATEGORY_FALLBACK_DISPATCH.get(rule.category)
        if fn is None:
            continue
        findings.extend(fn(conv, rule))
    return findings
