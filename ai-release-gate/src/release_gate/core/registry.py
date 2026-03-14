"""Registry for baselines and release candidates."""

from __future__ import annotations

from typing import Any

from release_gate.models import Baseline, ReleaseCandidate


class Registry:
    """Manages baselines and candidates. Backed by the store layer."""

    def __init__(self, store=None):
        self._store = store
        self._baselines: dict[str, Baseline] = {}
        self._candidates: dict[str, ReleaseCandidate] = {}

    def register_baseline(
        self,
        name: str,
        config: dict[str, Any] | None = None,
        description: str = "",
    ) -> Baseline:
        baseline = Baseline(name=name, config=config or {}, description=description)
        self._baselines[baseline.id] = baseline
        if self._store:
            self._store.save_baseline(baseline)
        return baseline

    def register_candidate(
        self,
        name: str,
        config: dict[str, Any] | None = None,
        description: str = "",
    ) -> ReleaseCandidate:
        candidate = ReleaseCandidate(name=name, config=config or {}, description=description)
        self._candidates[candidate.id] = candidate
        if self._store:
            self._store.save_candidate(candidate)
        return candidate

    def get_baseline(self, baseline_id: str) -> Baseline | None:
        return self._baselines.get(baseline_id)

    def get_candidate(self, candidate_id: str) -> ReleaseCandidate | None:
        return self._candidates.get(candidate_id)

    def list_baselines(self) -> list[Baseline]:
        return list(self._baselines.values())

    def list_candidates(self) -> list[ReleaseCandidate]:
        return list(self._candidates.values())
