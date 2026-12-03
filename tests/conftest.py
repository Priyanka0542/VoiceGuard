"""Shared pytest fixtures for VoiceGuard tests."""

from __future__ import annotations

from pathlib import Path
from typing import Dict

import pytest

from voiceguard.policy.loader import load_policies_from_dir
from voiceguard.policy.models import PolicyConfig


@pytest.fixture(scope="session")
def policies() -> Dict[str, PolicyConfig]:
    return load_policies_from_dir(Path("policies"))


@pytest.fixture(scope="session")
def baseline_policy(policies: Dict[str, PolicyConfig]) -> PolicyConfig:
    return policies["1.0.0"]


@pytest.fixture(scope="session")
def strict_policy(policies: Dict[str, PolicyConfig]) -> PolicyConfig:
    return policies["1.1.0"]
