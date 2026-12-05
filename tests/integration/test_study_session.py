import sqlite3
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from llp.bootstrap import create_study_app, import_catalog_main
from llp.modules.catalog.adapters.sqlite import SqliteCatalog
from llp.modules.catalog.public import CatalogSnapshot, Lesson, Vocabulary
from llp.modules.grading.public import AnswerScript

_PRESENTATIONS = "/api/study/presentations"
_LESSON = {"lesson_id": "demo-first-lesson"}


@dataclass
class Clock:
    now: datetime = datetime(2026, 12, 1, 10, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def database(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "study.sqlite3"
    monkeypatch.setattr(sys, "argv", ["llp-import-catalog", "--database", str(path)])
    assert import_catalog_main() == 0
    return path


def _client(database: Path, clock: Clock) -> TestClient:
    return TestClient(create_study_app(database, clock), base_url="http://127.0.0.1")


@pytest.mark.parametrize("answer", [" かばん ", "鞄"])
def test_known_word_is_graded_and_scheduled_offline(database: Path, answer: str) -> None:
    clock = Clock()
    with _client(database, clock) as client:
        lessons = client.get("/api/study/lessons").json()
        assert lessons[0]["id"] == _LESSON["lesson_id"]
        assert lessons[0]["word_count"] == 3
        response = client.post(_PRESENTATIONS, json=_LESSON)
        assert response.status_code == 200
        card = response.json()
        assert card["prompt_ru"] == "сумка"
        assert "answer_ja" not in card
        assert "accepted_ja" not in card
        response = client.post(
            f"{_PRESENTATIONS}/{card['id']}/answer", json={"action": "answer", "answer": answer}
        )
        assert response.status_code == 200
        result = response.json()
        assert result["verdict"] == "correct"
        assert result["accepted_ja"] == ["かばん", "鞄"]
        assert result["first_recall"] == "remembered"
        assert result["phase"] == "review"
        delay = datetime.fromisoformat(result["next_due_at"]) - clock.now
        assert delay.total_seconds() / 86400 == pytest.approx(1.90528339886)


def test_repeat_after_restart_reuses_presentation_and_saved_answer(database: Path) -> None:
    clock = Clock()
    with _client(database, clock) as client:
        card = client.post(_PRESENTATIONS, json=_LESSON).json()
        assert client.post(_PRESENTATIONS, json=_LESSON).json() == card

    with _client(database, clock) as client:
        assert client.post(_PRESENTATIONS, json=_LESSON).json() == card
        url = f"{_PRESENTATIONS}/{card['id']}/answer"
        clock.now += timedelta(seconds=15)
        result = client.post(url, json={"action": "dont_know"}).json()
        assert result["verdict"] == "incorrect"
        assert result["first_recall"] == "not_remembered"
        assert result["phase"] == "learning"
        due_at = clock.now + timedelta(minutes=10)
        assert datetime.fromisoformat(result["next_due_at"]) == due_at

    clock.now = due_at
    with _client(database, clock) as client:
        assert client.post(url, json={"action": "answer", "answer": "鞄"}).json() == result
        repeat = client.post(_PRESENTATIONS, json=_LESSON).json()
        assert repeat["word_id"] == card["word_id"]
        assert repeat["id"] != card["id"]
        learned = client.post(
            f"{_PRESENTATIONS}/{repeat['id']}/answer",
            json={"action": "answer", "answer": "かばん"},
        ).json()
        assert learned["phase"] == "review"
        assert learned["first_recall"] is None


def test_timeout_closes_presentation_without_revealing_or_learning(database: Path) -> None:
    with _client(database, Clock()) as client:
        card = client.post(_PRESENTATIONS, json=_LESSON).json()
        url = f"{_PRESENTATIONS}/{card['id']}/answer"
        assert client.post(url, json={"action": "answer", "answer": "   "}).status_code == 422
        result = client.post(url, json={"action": "timeout"}).json()
        assert result["verdict"] == "unverified"
        assert result["answer_ja"] is None and result["accepted_ja"] == []
        assert result["next_due_at"] is None
        next_card = client.post(_PRESENTATIONS, json=_LESSON).json()
        assert next_card["id"] != card["id"]
        assert next_card["word_id"] == card["word_id"]


def test_stale_presentation_cannot_overwrite_a_newer_review(database: Path) -> None:
    catalog = SqliteCatalog(database)
    original = catalog.load()
    assert original is not None
    other_lesson = Lesson("other", "Other lesson", ("demo-bag",), ())
    catalog.replace(replace(original, lessons=(*original.lessons, other_lesson)))

    with _client(database, Clock()) as client:
        first = client.post(_PRESENTATIONS, json=_LESSON).json()
        other = client.post(_PRESENTATIONS, json={"lesson_id": "other"}).json()
        assert first["word_id"] == other["word_id"]
        payload = {"action": "answer", "answer": "鞄"}
        assert (
            client.post(f"{_PRESENTATIONS}/{first['id']}/answer", json=payload).status_code == 200
        )
        assert (
            client.post(f"{_PRESENTATIONS}/{other['id']}/answer", json=payload).status_code == 409
        )
        assert client.post(_PRESENTATIONS, json={"lesson_id": "other"}).status_code == 204
        assert client.post(_PRESENTATIONS, json={"lesson_id": "missing"}).status_code == 404


def test_new_card_limit_resets_on_the_next_utc_day(database: Path) -> None:
    clock = Clock()
    words = tuple(Vocabulary(f"word-{i}", f"слово {i}", "本", ("本",)) for i in range(11))
    lesson = Lesson("many", "Many words", tuple(word.id for word in words), ())
    SqliteCatalog(database).replace(CatalogSnapshot(words, (), (lesson,)))

    with _client(database, clock) as client:
        for word in words[:10]:
            card = client.post(_PRESENTATIONS, json={"lesson_id": lesson.id}).json()
            assert card["word_id"] == word.id
            response = client.post(
                f"{_PRESENTATIONS}/{card['id']}/answer", json={"action": "answer", "answer": "本"}
            )
            assert response.status_code == 200
        assert client.post(_PRESENTATIONS, json={"lesson_id": lesson.id}).status_code == 204
        clock.now += timedelta(days=1)
        card = client.post(_PRESENTATIONS, json={"lesson_id": lesson.id}).json()
        assert card["word_id"] == words[10].id


def test_concurrent_retries_record_one_attempt_and_one_progress_update(database: Path) -> None:
    clock = Clock()
    with _client(database, clock) as client:
        card = client.post(_PRESENTATIONS, json=_LESSON).json()
        url = f"{_PRESENTATIONS}/{card['id']}/answer"

        def send(answer: str) -> tuple[int, str]:
            response = client.post(url, json={"action": "answer", "answer": answer})
            return response.status_code, response.text

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(send, ("鞄", "本")))
        assert results[0] == results[1]
        assert results[0][0] == 200
    with closing(sqlite3.connect(database)) as conn:
        assert conn.execute("SELECT COUNT(*) FROM study_attempts").fetchone() == (1,)
        assert conn.execute("SELECT version FROM study_progress").fetchone() == (1,)


def test_failed_progress_write_rolls_back_the_attempt(database: Path) -> None:
    with _client(database, Clock()) as client, closing(sqlite3.connect(database)) as conn:
        card = client.post(_PRESENTATIONS, json=_LESSON).json()
        conn.execute(
            """
            CREATE TRIGGER reject_progress BEFORE INSERT ON study_progress
            BEGIN SELECT RAISE(ABORT, 'progress rejected'); END
            """
        )
        url = f"{_PRESENTATIONS}/{card['id']}/answer"
        with pytest.raises(sqlite3.IntegrityError, match="progress rejected"):
            client.post(url, json={"action": "dont_know"})
        assert conn.execute("SELECT COUNT(*) FROM study_attempts").fetchone() == (0,)
        assert client.post(_PRESENTATIONS, json=_LESSON).json() == card

        conn.execute("DROP TRIGGER reject_progress")
        assert client.post(url, json={"action": "dont_know"}).status_code == 200


@pytest.mark.parametrize(
    ("answer", "verdict", "script_mismatch"),
    [
        (" 食べる ", "correct", None),
        ("たべる", "incorrect", "kanji"),
        ("taberu", "incorrect", None),
    ],
)
def test_required_spelling_is_snapshotted_and_graded_after_restart(
    database: Path, answer: str, verdict: str, script_mismatch: str | None
) -> None:
    store = SqliteCatalog(database)
    word = Vocabulary("eat", "есть", "たべる", ("たべる", "食べる"), AnswerScript.KANJI)
    lesson = Lesson("spelling", "Написание", (word.id,), ())
    snapshot = CatalogSnapshot((word,), (), (lesson,))
    store.replace(snapshot)
    clock = Clock()
    with _client(database, clock) as client:
        card = client.post(_PRESENTATIONS, json={"lesson_id": lesson.id}).json()
        assert card["required_script"] == "kanji"
        assert "accepted_ja" not in card

    store.replace(replace(snapshot, vocabulary=(replace(word, required_script=None),)))
    with _client(database, clock) as client:
        assert client.post(_PRESENTATIONS, json={"lesson_id": lesson.id}).json() == card
        url = f"{_PRESENTATIONS}/{card['id']}/answer"
        response = client.post(url, json={"action": "answer", "answer": answer})
        assert response.status_code == 200
        result = response.json()
        assert result["verdict"] == verdict
        assert result["script_mismatch"] == script_mismatch
        assert result["answer_ja"] == "食べる"
        assert result["accepted_ja"] == ["食べる"]
        assert client.post(url, json={"action": "dont_know"}).json() == result


def test_old_presentation_with_mixed_spelling_survives_database_upgrade(database: Path) -> None:
    word = Vocabulary("t-shirt", "футболка", "Tシャツ", ("Tシャツ",))
    lesson = Lesson("clothes", "Одежда", (word.id,), ())
    SqliteCatalog(database).replace(CatalogSnapshot((word,), (), (lesson,)))
    clock = Clock()
    with _client(database, clock) as client:
        card = client.post(_PRESENTATIONS, json={"lesson_id": lesson.id}).json()

    with closing(sqlite3.connect(database)) as conn:
        conn.execute("ALTER TABLE study_presentations DROP COLUMN required_script")

    with _client(database, clock) as client:
        assert client.post(_PRESENTATIONS, json={"lesson_id": lesson.id}).json() == card
        result = client.post(
            f"{_PRESENTATIONS}/{card['id']}/answer", json={"action": "answer", "answer": "Tシャツ"}
        ).json()
        assert result["verdict"] == "correct"
        assert result["script_mismatch"] is None
