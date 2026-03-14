"""Tests for the core release gate engine."""

from release_gate.config import SuiteConfig, TestCaseConfig
from release_gate.core.comparator import compare_suites
from release_gate.core.gate import Gate
from release_gate.core.registry import Registry
from release_gate.core.report import generate_report, generate_report_text
from release_gate.core.runner import DummyBackend, run_suite
from release_gate.models import Baseline, ReleaseCandidate, ReleaseStatus, ThresholdPolicy


def _make_suite():
    return SuiteConfig(
        name="doc-extraction",
        tests=[
            TestCaseConfig(name="invoice-total", input="extract total", expected="$100.00"),
            TestCaseConfig(name="invoice-date", input="extract date", expected="2025-01-15"),
            TestCaseConfig(
                name="has-signature",
                input="check signature",
                expected="signature found",
                method="contains",
            ),
        ],
    )


def _make_baseline_config():
    return {
        "responses": {
            "extract total": "$100.00",
            "extract date": "2025-01-15",
            "check signature": "Yes, signature found in document",
        }
    }


def _make_candidate_config_good():
    return {
        "responses": {
            "extract total": "$100.00",
            "extract date": "2025-01-15",
            "check signature": "Signature found on page 2",
        }
    }


def _make_candidate_config_bad():
    return {
        "responses": {
            "extract total": "$99.00",  # regression
            "extract date": "2025-01-15",
            "check signature": "No signature detected",  # regression
        }
    }


class TestRunner:
    def test_run_suite_all_pass(self):
        suite = _make_suite()
        backend = DummyBackend()
        result = run_suite(suite, backend, _make_baseline_config())
        assert result.total == 3
        assert result.passed == 3
        assert result.pass_rate == 1.0

    def test_run_suite_with_failures(self):
        suite = _make_suite()
        backend = DummyBackend()
        result = run_suite(suite, backend, _make_candidate_config_bad())
        assert result.total == 3
        assert result.failed == 2
        assert result.pass_rate < 1.0

    def test_contains_method(self):
        suite = SuiteConfig(
            name="test",
            tests=[
                TestCaseConfig(
                    name="t1", input="q", expected="hello", method="contains"
                )
            ],
        )
        backend = DummyBackend({"q": "well hello there"})
        result = run_suite(suite, backend, {})
        assert result.passed == 1


class TestComparator:
    def test_no_regressions(self):
        suite = _make_suite()
        backend = DummyBackend()
        baseline_result = run_suite(suite, backend, _make_baseline_config())
        candidate_result = run_suite(suite, backend, _make_candidate_config_good())
        comparison = compare_suites(baseline_result, candidate_result)
        assert not comparison.has_regressions
        assert comparison.pass_rate_delta == 0.0

    def test_detects_regressions(self):
        suite = _make_suite()
        backend = DummyBackend()
        baseline_result = run_suite(suite, backend, _make_baseline_config())
        candidate_result = run_suite(suite, backend, _make_candidate_config_bad())
        comparison = compare_suites(baseline_result, candidate_result)
        assert comparison.has_regressions
        assert len(comparison.regressions) == 2


class TestGate:
    def test_passing_release(self):
        suite = _make_suite()
        baseline = Baseline(name="v1.0", config=_make_baseline_config())
        candidate = ReleaseCandidate(name="v1.1", config=_make_candidate_config_good())
        backend = DummyBackend()

        gate = Gate(policy=ThresholdPolicy(min_pass_rate=0.9))
        decision = gate.evaluate(baseline, candidate, [suite], backend)
        assert decision.status == ReleaseStatus.PASSED
        assert len(decision.blockers) == 0

    def test_failing_release(self):
        suite = _make_suite()
        baseline = Baseline(name="v1.0", config=_make_baseline_config())
        candidate = ReleaseCandidate(name="v1.1-bad", config=_make_candidate_config_bad())
        backend = DummyBackend()

        gate = Gate(policy=ThresholdPolicy(min_pass_rate=0.9, max_regression_delta=0.01))
        decision = gate.evaluate(baseline, candidate, [suite], backend)
        assert decision.status == ReleaseStatus.FAILED
        assert len(decision.blockers) > 0

    def test_blocked_pending_approval(self):
        suite = _make_suite()
        baseline = Baseline(name="v1.0", config=_make_baseline_config())
        candidate = ReleaseCandidate(name="v1.1", config=_make_candidate_config_good())
        backend = DummyBackend()

        policy = ThresholdPolicy(
            min_pass_rate=0.9,
            require_approval=True,
            required_approvers=["alice"],
        )
        gate = Gate(policy=policy)
        decision = gate.evaluate(baseline, candidate, [suite], backend)
        assert decision.status == ReleaseStatus.BLOCKED

        decision = gate.approve(decision, "alice")
        assert decision.status == ReleaseStatus.PASSED


class TestReport:
    def test_generate_text_report(self):
        suite = _make_suite()
        baseline = Baseline(name="v1.0", config=_make_baseline_config())
        candidate = ReleaseCandidate(name="v1.1", config=_make_candidate_config_good())
        backend = DummyBackend()

        gate = Gate()
        decision = gate.evaluate(baseline, candidate, [suite], backend)
        report = generate_report_text(decision)
        assert "PASSED" in report
        assert "v1.1" in report

    def test_generate_markdown_report(self):
        suite = _make_suite()
        baseline = Baseline(name="v1.0", config=_make_baseline_config())
        candidate = ReleaseCandidate(name="v1.1", config=_make_candidate_config_good())
        backend = DummyBackend()

        gate = Gate()
        decision = gate.evaluate(baseline, candidate, [suite], backend)
        report = generate_report(decision)
        assert "# Release Gate Report" in report
        assert "PASSED" in report


class TestRegistry:
    def test_register_and_list(self):
        registry = Registry()
        b = registry.register_baseline("v1.0", {"model": "gpt-4"})
        c = registry.register_candidate("v1.1", {"model": "gpt-4-turbo"})
        assert len(registry.list_baselines()) == 1
        assert len(registry.list_candidates()) == 1
        assert registry.get_baseline(b.id) is not None
        assert registry.get_candidate(c.id) is not None
