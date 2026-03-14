"""Domain models for the release gate system."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class ReleaseStatus(str, Enum):
    PENDING = "pending"
    PASSED = "passed"
    FAILED = "failed"
    BLOCKED = "blocked"


class TestResult(BaseModel):
    """Result of a single regression test case."""

    name: str
    passed: bool
    score: float | None = None
    baseline_score: float | None = None
    delta: float | None = None
    details: str = ""


class SuiteResult(BaseModel):
    """Aggregated result of running a full regression suite."""

    suite_name: str
    total: int
    passed: int
    failed: int
    pass_rate: float
    baseline_pass_rate: float | None = None
    tests: list[TestResult] = []


class ReleaseCandidate(BaseModel):
    """A candidate configuration to evaluate for release."""

    id: str = Field(default_factory=lambda: uuid.uuid4().hex[:12])
    name: str
    description: str = ""
    config: dict[str, Any] = {}
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class Baseline(BaseModel):
    """The current production baseline to compare against."""

    id: str = Field(default_factory=lambda: uuid.uuid4().hex[:12])
    name: str
    description: str = ""
    config: dict[str, Any] = {}
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ThresholdPolicy(BaseModel):
    """Policy thresholds that must be met for a release to pass."""

    min_pass_rate: float = 0.95
    max_regression_delta: float = 0.05
    require_approval: bool = False
    required_approvers: list[str] = []


class ReleaseDecision(BaseModel):
    """The final gate decision for a release candidate."""

    id: str = Field(default_factory=lambda: uuid.uuid4().hex[:12])
    candidate: ReleaseCandidate
    baseline: Baseline
    status: ReleaseStatus = ReleaseStatus.PENDING
    suite_results: list[SuiteResult] = []
    policy: ThresholdPolicy = Field(default_factory=ThresholdPolicy)
    blockers: list[str] = []
    approved_by: list[str] = []
    decided_at: datetime | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    def is_approved(self) -> bool:
        if not self.policy.require_approval:
            return True
        return all(a in self.approved_by for a in self.policy.required_approvers)
