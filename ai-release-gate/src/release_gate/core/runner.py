"""Regression suite runner — executes test cases against a model/config."""

from __future__ import annotations

import re
from typing import Any, Callable, Protocol

from release_gate.config import SuiteConfig, TestCaseConfig
from release_gate.models import SuiteResult, TestResult


class ModelBackend(Protocol):
    """Protocol for a model backend that can generate responses."""

    def generate(self, input_text: str, config: dict[str, Any]) -> str: ...


class DummyBackend:
    """A dummy backend that returns the config's 'responses' mapping or empty string."""

    def __init__(self, responses: dict[str, str] | None = None):
        self._responses = responses or {}

    def generate(self, input_text: str, config: dict[str, Any]) -> str:
        responses = config.get("responses", self._responses)
        return responses.get(input_text, "")


class CallableBackend:
    """Wraps a callable as a model backend."""

    def __init__(self, fn: Callable[[str, dict[str, Any]], str]):
        self._fn = fn

    def generate(self, input_text: str, config: dict[str, Any]) -> str:
        return self._fn(input_text, config)


def _evaluate_test(
    test: TestCaseConfig,
    actual: str,
) -> TestResult:
    """Evaluate a single test case against the actual output."""
    if test.method == "exact":
        passed = actual.strip() == test.expected.strip()
        score = 1.0 if passed else 0.0
    elif test.method == "contains":
        passed = test.expected.strip().lower() in actual.strip().lower()
        score = 1.0 if passed else 0.0
    elif test.method == "regex":
        passed = bool(re.search(test.expected, actual))
        score = 1.0 if passed else 0.0
    elif test.method == "score":
        # For score-based evaluation, the expected field is a minimum threshold.
        # The actual output should be parseable as a float.
        try:
            score = float(actual)
        except ValueError:
            score = 0.0
        threshold = test.threshold if test.threshold is not None else float(test.expected)
        passed = score >= threshold
    else:
        passed = actual.strip() == test.expected.strip()
        score = 1.0 if passed else 0.0

    return TestResult(
        name=test.name,
        passed=passed,
        score=score,
        details=f"expected={test.expected!r}, actual={actual!r}, method={test.method}",
    )


def run_suite(
    suite: SuiteConfig,
    backend: ModelBackend,
    config: dict[str, Any],
) -> SuiteResult:
    """Run all tests in a suite against a backend with the given config."""
    results: list[TestResult] = []
    for test in suite.tests:
        actual = backend.generate(test.input, config)
        result = _evaluate_test(test, actual)
        results.append(result)

    passed = sum(1 for r in results if r.passed)
    total = len(results)
    pass_rate = passed / total if total > 0 else 0.0

    return SuiteResult(
        suite_name=suite.name,
        total=total,
        passed=passed,
        failed=total - passed,
        pass_rate=pass_rate,
        tests=results,
    )
