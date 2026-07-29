"""Transactional incident and event ledger for API support incidents."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator


class IncidentStore:
    def __init__(self, database: Path) -> None:
        self.database = database
        self.database.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.database)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
            connection.commit()
        finally:
            connection.close()

    def initialize(self) -> None:
        with self.connect() as connection:
            connection.executescript(
                """
                PRAGMA journal_mode = WAL;
                CREATE TABLE IF NOT EXISTS incidents (
                    id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL,
                    classification TEXT NOT NULL, title TEXT NOT NULL,
                    priority TEXT NOT NULL, confidence TEXT NOT NULL,
                    status TEXT NOT NULL, owner TEXT, created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL, diagnosis_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS incident_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, incident_id TEXT NOT NULL,
                    actor TEXT NOT NULL, action TEXT NOT NULL, note TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(incident_id) REFERENCES incidents(id)
                );
                CREATE INDEX IF NOT EXISTS idx_incidents_updated ON incidents(updated_at DESC);
                CREATE INDEX IF NOT EXISTS idx_incidents_fingerprint ON incidents(fingerprint);
                CREATE INDEX IF NOT EXISTS idx_events_incident ON incident_events(incident_id, id);
                """
            )

    def create(self, incident: dict[str, Any]) -> None:
        with self.connect() as connection:
            connection.execute(
                """INSERT INTO incidents
                (id, fingerprint, classification, title, priority, confidence, status, owner, created_at, updated_at, diagnosis_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    incident["id"],
                    incident["fingerprint"],
                    incident["classification"],
                    incident["title"],
                    incident["priority"],
                    incident["confidence"],
                    incident["status"],
                    incident["owner"],
                    incident["created_at"],
                    incident["updated_at"],
                    json.dumps(incident["diagnosis"], sort_keys=True),
                ),
            )
            connection.execute(
                "INSERT INTO incident_events (incident_id, actor, action, note, created_at) VALUES (?, ?, ?, ?, ?)",
                (incident["id"], "system", "created", "Incident created from sanitized evidence.", incident["created_at"]),
            )

    def list(self, limit: int = 50, status: str | None = None) -> list[dict[str, Any]]:
        query, values = "SELECT * FROM incidents", []
        if status:
            query += " WHERE status = ?"
            values.append(status)
        query += " ORDER BY updated_at DESC LIMIT ?"
        values.append(limit)
        with self.connect() as connection:
            rows = connection.execute(query, values).fetchall()
        return [self._incident(row) for row in rows]

    def get(self, incident_id: str) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute("SELECT * FROM incidents WHERE id = ?", (incident_id,)).fetchone()
            events = connection.execute(
                "SELECT actor, action, note, created_at FROM incident_events WHERE incident_id = ? ORDER BY id",
                (incident_id,),
            ).fetchall()
        return {**self._incident(row), "events": [dict(event) for event in events]} if row else None

    def transition(
        self, incident_id: str, *, status: str, owner: str | None, actor: str, note: str, updated_at: str
    ) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute("SELECT * FROM incidents WHERE id = ?", (incident_id,)).fetchone()
            if not row:
                return None
            next_owner = owner if owner is not None else row["owner"]
            connection.execute(
                "UPDATE incidents SET status = ?, owner = ?, updated_at = ? WHERE id = ?",
                (status, next_owner, updated_at, incident_id),
            )
            connection.execute(
                "INSERT INTO incident_events (incident_id, actor, action, note, created_at) VALUES (?, ?, ?, ?, ?)",
                (incident_id, actor, f"status:{status}", note, updated_at),
            )
            updated = connection.execute("SELECT * FROM incidents WHERE id = ?", (incident_id,)).fetchone()
        return self._incident(updated)

    def metrics(self, now: str) -> dict[str, Any]:
        with self.connect() as connection:
            total = connection.execute("SELECT count(*) FROM incidents").fetchone()[0]
            open_count = connection.execute("SELECT count(*) FROM incidents WHERE status != 'resolved'").fetchone()[0]
            groups = connection.execute(
                "SELECT classification, priority, count(*) AS count FROM incidents GROUP BY classification, priority ORDER BY count DESC"
            ).fetchall()
            recurring = connection.execute(
                "SELECT fingerprint, classification, count(*) AS count FROM incidents GROUP BY fingerprint, classification HAVING count(*) > 1 ORDER BY count DESC"
            ).fetchall()
        return {
            "total_incidents": total,
            "open_incidents": open_count,
            "breakdown": [dict(row) for row in groups],
            "recurring_fingerprints": [dict(row) for row in recurring],
            "generated_at": now,
        }

    @staticmethod
    def _incident(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "fingerprint": row["fingerprint"],
            "classification": row["classification"],
            "title": row["title"],
            "priority": row["priority"],
            "confidence": row["confidence"],
            "status": row["status"],
            "owner": row["owner"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "diagnosis": json.loads(row["diagnosis_json"]),
        }
