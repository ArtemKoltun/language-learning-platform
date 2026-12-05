import json
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import asdict
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from uuid import UUID

from llp.modules.grading.public import SemanticAssessment

from ..application.ports import StudyTransaction
from ..domain import AnswerResult, FirstRecall, Phase, Presentation, Progress, Submission, Verdict
from .outbox import initialize_outbox

_SCHEMA = """
CREATE TABLE IF NOT EXISTS study_progress (
    word_id TEXT PRIMARY KEY NOT NULL,
    phase TEXT NOT NULL,
    strength REAL,
    practiced_at TEXT NOT NULL,
    due_at TEXT NOT NULL,
    version INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS study_presentations (
    id TEXT PRIMARY KEY NOT NULL,
    lesson_id TEXT NOT NULL,
    word_id TEXT NOT NULL,
    prompt_ru TEXT NOT NULL,
    answer_ja TEXT NOT NULL,
    accepted_ja TEXT NOT NULL,
    presented_at TEXT NOT NULL,
    card_version INTEGER NOT NULL,
    closed INTEGER NOT NULL DEFAULT 0
);
CREATE UNIQUE INDEX IF NOT EXISTS study_one_open_per_lesson
    ON study_presentations (lesson_id) WHERE closed = 0;
CREATE INDEX IF NOT EXISTS study_new_words_by_day
    ON study_presentations (presented_at, word_id) WHERE card_version = 0;
CREATE TABLE IF NOT EXISTS study_attempts (
    presentation_id TEXT PRIMARY KEY NOT NULL REFERENCES study_presentations (id),
    action TEXT NOT NULL,
    submitted_answer TEXT,
    answered_at TEXT NOT NULL,
    verdict TEXT NOT NULL,
    next_due_at TEXT,
    phase TEXT NOT NULL,
    first_recall TEXT,
    predicted_retention REAL
);
CREATE INDEX IF NOT EXISTS study_attempts_by_day ON study_attempts (answered_at, verdict);
CREATE TABLE IF NOT EXISTS study_semantic_assessments (
    presentation_id TEXT PRIMARY KEY NOT NULL REFERENCES study_attempts (presentation_id),
    payload TEXT NOT NULL
);
"""


class SqliteStudy:
    def __init__(self, path: Path) -> None:
        self._path = path
        with closing(sqlite3.connect(path, autocommit=True)) as conn:
            conn.executescript(_SCHEMA)
            initialize_outbox(conn)

    def counts_for_day(self, day: date) -> dict[Verdict, int]:
        since = datetime.combine(day, time.min, tzinfo=UTC)
        until = datetime.combine(day, time.max, tzinfo=UTC)
        with closing(sqlite3.connect(self._path, autocommit=True)) as conn:
            rows = conn.execute(
                """
                SELECT verdict, COUNT(*) FROM study_attempts
                WHERE answered_at >= ? AND answered_at <= ? GROUP BY verdict
                """,
                (since.isoformat(), until.isoformat()),
            )
            return {Verdict(verdict): count for verdict, count in rows}

    @contextmanager
    def transaction(self) -> Iterator[StudyTransaction]:
        with closing(sqlite3.connect(self._path, autocommit=True)) as conn:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            conn.execute("BEGIN IMMEDIATE")
            # Closing the connection rolls back an unfinished transaction on error.
            yield _Session(conn)
            conn.execute("COMMIT")


def _presentation(row: sqlite3.Row | None) -> Presentation | None:
    if row is None:
        return None
    return Presentation(
        UUID(row["id"]),
        row["lesson_id"],
        row["word_id"],
        row["prompt_ru"],
        row["answer_ja"],
        tuple(json.loads(row["accepted_ja"])),
        datetime.fromisoformat(row["presented_at"]),
        row["card_version"],
        bool(row["closed"]),
    )


class _Session:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def progress_for(self, word_ids: tuple[str, ...]) -> dict[str, Progress]:
        rows = self._conn.execute(
            """
            SELECT s.* FROM json_each(?) AS words
            JOIN study_progress AS s ON s.word_id = words.value
            """,
            (json.dumps(word_ids),),
        )
        return {
            row["word_id"]: Progress(
                Phase(row["phase"]),
                row["strength"],
                datetime.fromisoformat(row["practiced_at"]),
                datetime.fromisoformat(row["due_at"]),
                row["version"],
            )
            for row in rows
        }

    def open_presentation(self, lesson_id: str) -> Presentation | None:
        return _presentation(
            self._conn.execute(
                "SELECT * FROM study_presentations WHERE lesson_id = ? AND closed = 0", (lesson_id,)
            ).fetchone()
        )

    def presentation(self, presentation_id: UUID) -> Presentation | None:
        return _presentation(
            self._conn.execute(
                "SELECT * FROM study_presentations WHERE id = ?", (str(presentation_id),)
            ).fetchone()
        )

    def new_words_since(self, since: datetime) -> set[str]:
        rows = self._conn.execute(
            """
            SELECT DISTINCT word_id FROM study_presentations
            WHERE card_version = 0 AND presented_at >= ? AND presented_at < ?
            """,
            (since.isoformat(), (since + timedelta(days=1)).isoformat()),
        )
        return {row["word_id"] for row in rows}

    def issue(self, presentation: Presentation) -> None:
        self._conn.execute(
            """
            INSERT INTO study_presentations (
                id, lesson_id, word_id, prompt_ru, answer_ja, accepted_ja, presented_at, card_version
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(presentation.id),
                presentation.lesson_id,
                presentation.word_id,
                presentation.prompt_ru,
                presentation.answer_ja,
                json.dumps(presentation.accepted_ja, ensure_ascii=False),
                presentation.presented_at.isoformat(),
                presentation.card_version,
            ),
        )

    def close(self, presentation_id: UUID) -> None:
        self._conn.execute(
            "UPDATE study_presentations SET closed = 1 WHERE id = ?", (str(presentation_id),)
        )

    def result(self, card: Presentation) -> AnswerResult | None:
        row = self._conn.execute(
            """
            SELECT attempt.*, semantic.payload AS semantic_payload
            FROM study_attempts AS attempt
            LEFT JOIN study_semantic_assessments AS semantic USING (presentation_id)
            WHERE attempt.presentation_id = ?
            """,
            (str(card.id),),
        ).fetchone()
        if row is None:
            return None
        verdict = Verdict(row["verdict"])
        reveal = verdict is not Verdict.UNVERIFIED
        payload = row["semantic_payload"]
        return AnswerResult(
            verdict,
            card.answer_ja if reveal else None,
            card.accepted_ja if reveal else (),
            datetime.fromisoformat(row["next_due_at"]) if row["next_due_at"] is not None else None,
            Phase(row["phase"]),
            FirstRecall(row["first_recall"]) if row["first_recall"] is not None else None,
            row["predicted_retention"],
            SemanticAssessment(**json.loads(payload)) if payload is not None else None,
        )

    def record(
        self,
        card: Presentation,
        submission: Submission,
        answered_at: datetime,
        result: AnswerResult,
        progress: Progress | None,
    ) -> None:
        self._conn.execute(
            """
            INSERT INTO study_attempts (
                presentation_id, action, submitted_answer, answered_at, verdict, next_due_at,
                phase, first_recall, predicted_retention
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(card.id),
                submission.action,
                submission.answer,
                answered_at.isoformat(),
                result.verdict,
                result.next_due_at.isoformat() if result.next_due_at else None,
                result.phase,
                result.first_recall,
                result.predicted_retention,
            ),
        )
        if result.semantic is not None:
            self._conn.execute(
                "INSERT INTO study_semantic_assessments (presentation_id, payload) VALUES (?, ?)",
                (str(card.id), json.dumps(asdict(result.semantic), ensure_ascii=False)),
            )
        if progress is not None:
            self._conn.execute(
                """
                INSERT INTO study_progress (word_id, phase, strength, practiced_at, due_at, version)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT (word_id) DO UPDATE SET
                    phase = excluded.phase, strength = excluded.strength,
                    practiced_at = excluded.practiced_at, due_at = excluded.due_at,
                    version = excluded.version
                """,
                (
                    card.word_id,
                    progress.phase,
                    progress.strength,
                    progress.practiced_at.isoformat(),
                    progress.due_at.isoformat(),
                    progress.version,
                ),
            )
        self._conn.execute(
            "INSERT INTO study_attempt_outbox (event_id, occurred_at, verdict) VALUES (?, ?, ?)",
            (str(card.id), answered_at.isoformat(), result.verdict),
        )
        self.close(card.id)
