"""Tests for the SQLite store."""

import tempfile
from pathlib import Path

from release_gate.config import SuiteConfig, TestCaseConfig
from release_gate.core.gate import Gate
from release_gate.core.runner import DummyBackend
from release_gate.models import Baseline, ReleaseCandidate, ThresholdPolicy
from release_gate.store import Store


class TestStore:
    def test_save_and_list_decisions(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "test.db"
            store = Store(db_path)

            baseline = Baseline(name="v1.0", config={"responses": {"q": "a"}})
            candidate = ReleaseCandidate(name="v1.1", config={"responses": {"q": "a"}})
            store.save_baseline(baseline)
            store.save_candidate(candidate)

            suite = SuiteConfig(
                name="test-suite",
                tests=[TestCaseConfig(name="t1", input="q", expected="a")],
            )

            gate = Gate(policy=ThresholdPolicy(min_pass_rate=0.5), store=store)
            backend = DummyBackend()
            decision = gate.evaluate(baseline, candidate, [suite], backend)

            decisions = store.list_decisions()
            assert len(decisions) == 1
            assert decisions[0]["status"] == "passed"
            assert decisions[0]["candidate_name"] == "v1.1"

            fetched = store.get_decision(decision.id)
            assert fetched is not None
            assert fetched["id"] == decision.id

            store.close()
