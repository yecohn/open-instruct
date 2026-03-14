"""Compares candidate results against baseline results to detect regressions."""

from __future__ import annotations

from release_gate.models import SuiteResult, TestResult


class ComparisonResult:
    """Result of comparing candidate vs baseline suite results."""

    def __init__(
        self,
        suite_name: str,
        baseline: SuiteResult,
        candidate: SuiteResult,
    ):
        self.suite_name = suite_name
        self.baseline = baseline
        self.candidate = candidate

    @property
    def pass_rate_delta(self) -> float:
        return self.candidate.pass_rate - self.baseline.pass_rate

    @property
    def regressions(self) -> list[TestResult]:
        """Tests that passed in baseline but failed in candidate."""
        baseline_passed = {t.name for t in self.baseline.tests if t.passed}
        return [t for t in self.candidate.tests if t.name in baseline_passed and not t.passed]

    @property
    def improvements(self) -> list[TestResult]:
        """Tests that failed in baseline but passed in candidate."""
        baseline_failed = {t.name for t in self.baseline.tests if not t.passed}
        return [t for t in self.candidate.tests if t.name in baseline_failed and t.passed]

    @property
    def has_regressions(self) -> bool:
        return len(self.regressions) > 0


def compare_suites(
    baseline: SuiteResult,
    candidate: SuiteResult,
) -> ComparisonResult:
    """Compare two suite results and identify regressions/improvements."""
    return ComparisonResult(
        suite_name=baseline.suite_name,
        baseline=baseline,
        candidate=candidate,
    )
