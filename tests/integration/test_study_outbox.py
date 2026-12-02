import sqlite3
import sys
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from llp.bootstrap import create_study_app, import_catalog_main
from llp.modules.statistics.sqlite import SqliteDailyStatistics
from llp.modules.study.adapters.outbox import SqliteOutbox
from llp.modules.study.application.publish_attempts import publish_pending
from llp.modules.study.public import StudyAttemptRecorded, Verdict

_NOW = datetime(2026, 12, 2, 12, tzinfo=UTC)
_CARDS = "/api/study/presentations"


@pytest.fixture
def database(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "study.sqlite3"
    monkeypatch.setattr(sys, "argv", ["llp-import-catalog", "--database", str(path)])
    assert import_catalog_main() == 0
    return path


def test_offline_attempt_stays_in_outbox_and_duplicate_does_not_change_summary(
    database: Path,
) -> None:
    app = create_study_app(database, lambda: _NOW)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        card = client.post(_CARDS, json={"lesson_id": "demo-first-lesson"}).json()
        answer = f"{_CARDS}/{card['id']}/answer"
        assert client.post(answer, json={"action": "answer", "answer": "鞄"}).status_code == 200
        assert client.post(answer, json={"action": "dont_know"}).json()["verdict"] == "correct"
        assert client.get("/api/statistics/daily").json() == {
            "day": "2026-12-02",
            "source": "local",
            "attempts": 1,
            "correct": 1,
            "incorrect": 0,
            "unverified": 0,
        }
        assert client.get("/api/statistics/daily?source=kafka").json()["attempts"] == 0
        assert client.get("/api/statistics/daily?day=2026-12-01").json()["attempts"] == 0

        outbox = SqliteOutbox(database)
        (event,) = outbox.pending(10)
        assert str(event.event_id) == card["id"]
        assert event.verdict is Verdict.CORRECT

        def disconnected(_event: StudyAttemptRecorded) -> None:
            raise RuntimeError("no acknowledgement")

        with pytest.raises(RuntimeError, match="no acknowledgement"):
            publish_pending(outbox, disconnected)
        assert outbox.pending(10) == (event,)

        sent: list[StudyAttemptRecorded] = []
        assert publish_pending(outbox, sent.append) == 1
        assert outbox.pending(10) == ()
        projection = SqliteDailyStatistics(database)
        assert projection.apply(sent[0])
        assert not projection.apply(sent[0])
        assert client.get("/api/statistics/daily?source=kafka").json()["correct"] == 1


def test_outbox_insert_failure_rolls_back_attempt_and_progress(database: Path) -> None:
    app = create_study_app(database, lambda: _NOW)
    with (
        TestClient(app, base_url="http://127.0.0.1") as client,
        closing(sqlite3.connect(database)) as conn,
    ):
        card = client.post(_CARDS, json={"lesson_id": "demo-first-lesson"}).json()
        conn.execute(
            """
            CREATE TRIGGER reject_outbox BEFORE INSERT ON study_attempt_outbox
            BEGIN SELECT RAISE(ABORT, 'outbox rejected'); END
            """
        )
        answer = f"{_CARDS}/{card['id']}/answer"
        with pytest.raises(sqlite3.IntegrityError, match="outbox rejected"):
            client.post(answer, json={"action": "dont_know"})
        assert conn.execute("SELECT COUNT(*) FROM study_attempts").fetchone() == (0,)
        assert conn.execute("SELECT COUNT(*) FROM study_progress").fetchone() == (0,)
        assert client.post(_CARDS, json={"lesson_id": "demo-first-lesson"}).json() == card


def test_existing_attempts_are_enqueued_once_when_upgrading_database(database: Path) -> None:
    app = create_study_app(database, lambda: _NOW)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        card = client.post(_CARDS, json={"lesson_id": "demo-first-lesson"}).json()
        assert client.post(f"{_CARDS}/{card['id']}/answer", json={"action": "timeout"}).is_success
    with closing(sqlite3.connect(database)) as conn:
        conn.execute("DROP TABLE study_attempt_outbox")
        conn.execute("DROP TABLE study_event_source")

    create_study_app(database, lambda: _NOW)
    outbox = SqliteOutbox(database)
    (event,) = outbox.pending(10)
    assert str(event.event_id) == card["id"]
    assert event.verdict is Verdict.UNVERIFIED
    outbox.mark_published(event.event_id)
    create_study_app(database, lambda: _NOW)
    assert SqliteOutbox(database).source_id == outbox.source_id
    assert SqliteOutbox(database).pending(10) == ()


def test_projection_can_retry_after_aggregate_write_failure(database: Path) -> None:
    projection = SqliteDailyStatistics(database)
    event = StudyAttemptRecorded(uuid4(), uuid4(), _NOW, Verdict.INCORRECT)
    with closing(sqlite3.connect(database)) as conn:
        conn.execute(
            """
            CREATE TRIGGER reject_statistics BEFORE INSERT ON statistics_daily
            BEGIN SELECT RAISE(ABORT, 'statistics rejected'); END
            """
        )
        with pytest.raises(sqlite3.IntegrityError, match="statistics rejected"):
            projection.apply(event)
        conn.execute("DROP TRIGGER reject_statistics")
    assert projection.apply(event)
    assert not projection.apply(event)
    assert projection.counts_for_day(_NOW.date()) == {Verdict.INCORRECT: 1}
