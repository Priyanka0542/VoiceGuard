"""Policy JSON loader and validator."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

from voiceguard.policy.models import (
    PolicyConfig,
    PolicyRule,
    RuleCategory,
    Severity,
    VerdictPolicy,
)


def parse_policy_dict(data: Dict[str, Any]) -> PolicyConfig:
    """Parse and validate a raw dictionary into an immutable PolicyConfig."""
    vp_raw = data.get("verdict_policy", {})
    verdict_policy = VerdictPolicy(
        block_on_severities=frozenset(
            Severity(s.upper()) for s in vp_raw.get("block_on_severities", ["CRITICAL"])
        ),
        flag_on_severities=frozenset(
            Severity(s.upper()) for s in vp_raw.get("flag_on_severities", ["LOW", "MEDIUM", "HIGH"])
        ),
        block_risk_score_threshold=int(vp_raw.get("block_risk_score_threshold", 75)),
        flag_risk_score_threshold=int(vp_raw.get("flag_risk_score_threshold", 20)),
    )

    rules = tuple(
        PolicyRule(
            rule_id=str(r["rule_id"]),
            name=str(r["name"]),
            category=RuleCategory(str(r["category"])),
            severity=Severity(str(r["severity"]).upper()),
            enabled=bool(r.get("enabled", True)),
            description=str(r.get("description", "")),
            parameters=dict(r.get("parameters", {})),
        )
        for r in data.get("rules", [])
    )

    return PolicyConfig(
        version=str(data["version"]),
        name=str(data["name"]),
        description=str(data.get("description", "")),
        verdict_policy=verdict_policy,
        rules=rules,
    )


def policy_to_dict(policy: PolicyConfig) -> Dict[str, Any]:
    """Serialize PolicyConfig back to JSON-compatible dictionary."""
    return {
        "version": policy.version,
        "name": policy.name,
        "description": policy.description,
        "verdict_policy": {
            "block_on_severities": sorted(s.value for s in policy.verdict_policy.block_on_severities),
            "flag_on_severities": sorted(s.value for s in policy.verdict_policy.flag_on_severities),
            "block_risk_score_threshold": policy.verdict_policy.block_risk_score_threshold,
            "flag_risk_score_threshold": policy.verdict_policy.flag_risk_score_threshold,
        },
        "rules": [
            {
                "rule_id": r.rule_id,
                "name": r.name,
                "category": r.category.value,
                "severity": r.severity.value,
                "enabled": r.enabled,
                "description": r.description,
                "parameters": r.parameters,
            }
            for r in policy.rules
        ],
    }


def load_policy_file(path: Path) -> PolicyConfig:
    """Load a single policy JSON file."""
    with path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    return parse_policy_dict(data)


def load_policies_from_dir(directory: Path) -> Dict[str, PolicyConfig]:
    """Load all *.json policy files from a directory keyed by version."""
    policies: Dict[str, PolicyConfig] = {}
    if not directory.exists():
        return policies
    for file_path in sorted(directory.glob("*.json")):
        cfg = load_policy_file(file_path)
        policies[cfg.version] = cfg
    return policies
