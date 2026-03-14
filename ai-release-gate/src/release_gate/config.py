"""Configuration loading from YAML files."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel


class TestCaseConfig(BaseModel):
    """A single test case definition."""

    name: str
    input: str
    expected: str
    method: str = "exact"  # exact, contains, score
    threshold: float | None = None
    tags: list[str] = []


class SuiteConfig(BaseModel):
    """A regression suite definition."""

    name: str
    description: str = ""
    tests: list[TestCaseConfig]
    tags: list[str] = []


class GateConfig(BaseModel):
    """Top-level gate configuration."""

    name: str = "default"
    description: str = ""
    baseline: dict[str, Any] = {}
    candidate: dict[str, Any] = {}
    suites: list[SuiteConfig] = []
    policy: dict[str, Any] = {}


def load_config(path: str | Path) -> GateConfig:
    """Load gate configuration from a YAML file."""
    path = Path(path)
    with open(path) as f:
        raw = yaml.safe_load(f)
    return GateConfig(**raw)


def load_suite(path: str | Path) -> SuiteConfig:
    """Load a single regression suite from a YAML file."""
    path = Path(path)
    with open(path) as f:
        raw = yaml.safe_load(f)
    return SuiteConfig(**raw)
