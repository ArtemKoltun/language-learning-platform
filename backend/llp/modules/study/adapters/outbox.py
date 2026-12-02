import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

from ..public import StudyAttemptRecorded, Verdict

_SCHEMA = (
    """
CREATE TABLE study_event_source (
    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
    id TEXT NOT NULL
)
""",
    """
CREATE TABLE study_attempt_outbox (
    event_id TEXT PRIMARY KEY NOT NULL REFERENCES study_attempts (presentation_id),
    occurred_at TEXT NOT NULL,
    verdict TEXT NOT NULL,
    published_at TEXT
)
""",
    """
CREATE INDEX study_outbox_pending
    ON study_attempt_outbox (occurred_at, event_id) WHERE published_at IS NULL
""",
)


def initialize_outbox(conn: sqlite3.Connection) -> None:
    conn.execute("BEGIN IMMEDIATE")
    exists = conn.execute(
        "SELECT 1 FROM sqlite_schema WHERE type = 'table' AND name = 'study_event_source'"
    ).fetchone()
    if exists is None:
        for statement in _SCHEMA:
            conn.execute(statement)
        conn.execute("INSERT INTO study_event_source VALUES (1, ?)", (str(uuid4()),))
        conn.execute(
            """
            INSERT INTO study_attempt_outbox (event_id, occurred_at, verdict)
            SELECT presentation_id, answered_at, verdict FROM study_attempts
            """
        )
    conn.execute("COMMIT")


class SqliteOutbox:
    def __init__(self, path: Path) -> None:
        self._path = path
        with closing(sqlite3.connect(path, autocommit=True)) as conn:
            row = conn.execute("SELECT id FROM study_event_source WHERE singleton = 1").fetchone()
        if row is None:
            raise RuntimeError("The study outbox has not been initialized")
        self.source_id = UUID(row[0])

    def pending(self, limit: int) -> tuple[StudyAttemptRecorded, ...]:
        with closing(sqlite3.connect(self._path, autocommit=True)) as conn:
            rows = conn.execute(
                """
                SELECT event_id, occurred_at, verdict FROM study_attempt_outbox
                WHERE published_at IS NULL ORDER BY occurred_at, event_id LIMIT ?
                """,
                (limit,),
            )
            return tuple(
                StudyAttemptRecorded(
                    UUID(event_id),
                    self.source_id,
                    datetime.fromisoformat(occurred_at),
                    Verdict(verdict),
                )
                for event_id, occurred_at, verdict in rows
            )

    def mark_published(self, event_id: UUID) -> None:
        with closing(sqlite3.connect(self._path, autocommit=True)) as conn:
            conn.execute(
                """
                UPDATE study_attempt_outbox SET published_at = ?
                WHERE event_id = ? AND published_at IS NULL
                """,
                (datetime.now(UTC).isoformat(), str(event_id)),
            )
