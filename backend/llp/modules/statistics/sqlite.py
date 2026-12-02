import sqlite3
from contextlib import closing
from datetime import UTC, date
from pathlib import Path

from llp.modules.study.public import StudyAttemptRecorded, Verdict

_SCHEMA = """
CREATE TABLE IF NOT EXISTS statistics_processed_events (
    event_id TEXT PRIMARY KEY NOT NULL
);
CREATE TABLE IF NOT EXISTS statistics_daily (
    day TEXT NOT NULL,
    verdict TEXT NOT NULL,
    count INTEGER NOT NULL,
    PRIMARY KEY (day, verdict)
);
"""


class SqliteDailyStatistics:
    def __init__(self, path: Path) -> None:
        self._path = path
        with closing(sqlite3.connect(path, autocommit=True)) as conn:
            conn.executescript(_SCHEMA)

    def apply(self, event: StudyAttemptRecorded) -> bool:
        day = event.occurred_at.astimezone(UTC).date().isoformat()
        with closing(sqlite3.connect(self._path, autocommit=True)) as conn:
            conn.execute("BEGIN IMMEDIATE")
            inserted = conn.execute(
                """
                INSERT INTO statistics_processed_events (event_id) VALUES (?)
                ON CONFLICT (event_id) DO NOTHING
                """,
                (str(event.event_id),),
            )
            if inserted.rowcount == 1:
                conn.execute(
                    """
                    INSERT INTO statistics_daily (day, verdict, count) VALUES (?, ?, 1)
                    ON CONFLICT (day, verdict) DO UPDATE SET count = count + 1
                    """,
                    (day, event.verdict),
                )
            conn.execute("COMMIT")
            return inserted.rowcount == 1

    def counts_for_day(self, day: date) -> dict[Verdict, int]:
        with closing(sqlite3.connect(self._path, autocommit=True)) as conn:
            rows = conn.execute(
                "SELECT verdict, count FROM statistics_daily WHERE day = ?", (day.isoformat(),)
            )
            return {Verdict(verdict): count for verdict, count in rows}
