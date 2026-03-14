"""SQLite persistence layer for audit trail and release history."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from release_gate.models import (
    Baseline,
    ReleaseCandidate,
    ReleaseDecision,
    ReleaseStatus,
    ThresholdPolicy,
)


class Store:
    """SQLite-backed store for baselines, candidates, and decisions."""

    def __init__(self, db_path: str | Path = "release_gate.db"):
        self._db_path = str(db_path)
        self._conn = sqlite3.connect(self._db_path)
        self._conn.row_factory = sqlite3.Row
        self._init_tables()

    def _init_tables(self):
        self._conn.executescript("""
            CREATE TABLE IF NOT EXISTS baselines (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                description TEXT DEFAULT '',
                config TEXT DEFAULT '{}',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS candidates (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                description TEXT DEFAULT '',
                config TEXT DEFAULT '{}',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS decisions (
                id TEXT PRIMARY KEY,
                candidate_id TEXT NOT NULL,
                baseline_id TEXT NOT NULL,
                status TEXT NOT NULL,
                suite_results TEXT DEFAULT '[]',
                policy TEXT DEFAULT '{}',
                blockers TEXT DEFAULT '[]',
                approved_by TEXT DEFAULT '[]',
                decided_at TEXT,
                created_at TEXT NOT NULL
            );
        """)
        self._conn.commit()

    def save_baseline(self, baseline: Baseline):
        self._conn.execute(
            "INSERT OR REPLACE INTO baselines (id, name, description, config, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                baseline.id,
                baseline.name,
                baseline.description,
                json.dumps(baseline.config),
                baseline.created_at.isoformat(),
            ),
        )
        self._conn.commit()

    def save_candidate(self, candidate: ReleaseCandidate):
        self._conn.execute(
            "INSERT OR REPLACE INTO candidates (id, name, description, config, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                candidate.id,
                candidate.name,
                candidate.description,
                json.dumps(candidate.config),
                candidate.created_at.isoformat(),
            ),
        )
        self._conn.commit()

    def save_decision(self, decision: ReleaseDecision):
        self._conn.execute(
            "INSERT OR REPLACE INTO decisions "
            "(id, candidate_id, baseline_id, status, suite_results, policy, "
            "blockers, approved_by, decided_at, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                decision.id,
                decision.candidate.id,
                decision.baseline.id,
                decision.status.value,
                json.dumps([s.model_dump() for s in decision.suite_results]),
                json.dumps(decision.policy.model_dump()),
                json.dumps(decision.blockers),
                json.dumps(decision.approved_by),
                decision.decided_at.isoformat() if decision.decided_at else None,
                decision.created_at.isoformat(),
            ),
        )
        self._conn.commit()

    def list_decisions(self, limit: int = 20) -> list[dict]:
        """List recent decisions as dicts (for CLI display)."""
        cursor = self._conn.execute(
            "SELECT d.id, d.status, d.decided_at, d.blockers, "
            "c.name as candidate_name, b.name as baseline_name "
            "FROM decisions d "
            "LEFT JOIN candidates c ON d.candidate_id = c.id "
            "LEFT JOIN baselines b ON d.baseline_id = b.id "
            "ORDER BY d.created_at DESC LIMIT ?",
            (limit,),
        )
        return [dict(row) for row in cursor.fetchall()]

    def get_decision(self, decision_id: str) -> dict | None:
        cursor = self._conn.execute("SELECT * FROM decisions WHERE id = ?", (decision_id,))
        row = cursor.fetchone()
        return dict(row) if row else None

    def close(self):
        self._conn.close()
