"""Release gate — the core decision engine."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from release_gate.config import GateConfig, SuiteConfig
from release_gate.core.comparator import ComparisonResult, compare_suites
from release_gate.core.runner import ModelBackend, run_suite
from release_gate.models import (
    Baseline,
    ReleaseCandidate,
    ReleaseDecision,
    ReleaseStatus,
    ThresholdPolicy,
)


class Gate:
    """The release gate. Runs suites, compares, and makes a pass/fail decision."""

    def __init__(
        self,
        policy: ThresholdPolicy | None = None,
        store=None,
    ):
        self.policy = policy or ThresholdPolicy()
        self._store = store

    def evaluate(
        self,
        baseline: Baseline,
        candidate: ReleaseCandidate,
        suites: list[SuiteConfig],
        backend: ModelBackend,
    ) -> ReleaseDecision:
        """Run the full gate evaluation pipeline."""
        decision = ReleaseDecision(
            candidate=candidate,
            baseline=baseline,
            policy=self.policy,
        )

        comparisons: list[ComparisonResult] = []
        blockers: list[str] = []

        for suite in suites:
            baseline_result = run_suite(suite, backend, baseline.config)
            candidate_result = run_suite(suite, backend, candidate.config)

            # Store baseline pass rate on candidate result for reporting
            candidate_result.baseline_pass_rate = baseline_result.pass_rate
            decision.suite_results.append(candidate_result)

            comparison = compare_suites(baseline_result, candidate_result)
            comparisons.append(comparison)

            # Check policy thresholds
            if candidate_result.pass_rate < self.policy.min_pass_rate:
                blockers.append(
                    f"Suite '{suite.name}': pass rate {candidate_result.pass_rate:.1%} "
                    f"< minimum {self.policy.min_pass_rate:.1%}"
                )

            if comparison.has_regressions:
                regression_rate = len(comparison.regressions) / comparison.baseline.total
                if regression_rate > self.policy.max_regression_delta:
                    blockers.append(
                        f"Suite '{suite.name}': {len(comparison.regressions)} regressions "
                        f"({regression_rate:.1%} regression rate > "
                        f"{self.policy.max_regression_delta:.1%} max)"
                    )

        decision.blockers = blockers

        if blockers:
            decision.status = ReleaseStatus.FAILED
        elif self.policy.require_approval and not decision.is_approved():
            decision.status = ReleaseStatus.BLOCKED
        else:
            decision.status = ReleaseStatus.PASSED

        decision.decided_at = datetime.now(timezone.utc)

        if self._store:
            self._store.save_decision(decision)

        return decision

    def approve(self, decision: ReleaseDecision, approver: str) -> ReleaseDecision:
        """Add an approval to a blocked decision."""
        if approver not in decision.approved_by:
            decision.approved_by.append(approver)

        if decision.status == ReleaseStatus.BLOCKED and decision.is_approved():
            if not decision.blockers:
                decision.status = ReleaseStatus.PASSED
                decision.decided_at = datetime.now(timezone.utc)

        if self._store:
            self._store.save_decision(decision)

        return decision
