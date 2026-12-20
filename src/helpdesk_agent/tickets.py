"""A tiny SQLite store for handoff tickets."""

from __future__ import annotations

import sqlite3
import threading
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS tickets (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at  TEXT NOT NULL,
    session_id  TEXT NOT NULL,
    question    TEXT NOT NULL,
    summary     TEXT NOT NULL,
    reason      TEXT NOT NULL,
    email       TEXT,
    status      TEXT NOT NULL DEFAULT 'open',
    resolved_at TEXT
)
"""


@dataclass(frozen=True)
class Ticket:
    id: int
    created_at: str
    session_id: str
    question: str
    summary: str
    reason: str
    email: str | None
    status: str
    resolved_at: str | None

    def to_dict(self) -> dict:
        return asdict(self)


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class TicketStore:
    def __init__(self, path: str | Path = "helpdesk.db") -> None:
        self._lock = threading.Lock()
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        with self._lock, self._db:
            self._db.execute(SCHEMA)

    def create(
        self, *, session_id: str, question: str, summary: str, reason: str, email: str | None
    ) -> Ticket:
        with self._lock, self._db:
            cur = self._db.execute(
                "INSERT INTO tickets (created_at, session_id, question, summary, reason, email)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (_now(), session_id, question, summary, reason, email),
            )
        ticket = self.get(cur.lastrowid or 0)
        assert ticket is not None
        return ticket

    def get(self, ticket_id: int) -> Ticket | None:
        with self._lock:
            row = self._db.execute("SELECT * FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
        return Ticket(**row) if row else None

    def list(self, status: str | None = None) -> list[Ticket]:
        sql, args = "SELECT * FROM tickets", ()
        if status:
            sql, args = sql + " WHERE status = ?", (status,)
        with self._lock:
            rows = self._db.execute(sql + " ORDER BY id DESC", args).fetchall()
        return [Ticket(**row) for row in rows]

    def set_email(self, ticket_id: int, email: str) -> Ticket | None:
        """Add an email to an open ticket that has none. Returns None if nothing changed."""
        with self._lock, self._db:
            cur = self._db.execute(
                "UPDATE tickets SET email = ? WHERE id = ? AND email IS NULL AND status = 'open'",
                (email, ticket_id),
            )
        return self.get(ticket_id) if cur.rowcount else None

    def resolve(self, ticket_id: int) -> Ticket | None:
        with self._lock, self._db:
            self._db.execute(
                "UPDATE tickets SET status = 'resolved', resolved_at = ?"
                " WHERE id = ? AND status = 'open'",
                (_now(), ticket_id),
            )
        return self.get(ticket_id)

    def close(self) -> None:
        self._db.close()
