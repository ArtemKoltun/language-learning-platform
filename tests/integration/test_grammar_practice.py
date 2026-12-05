import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from llp.bootstrap import create_study_app, import_catalog_main

_GRAMMAR = "/api/grammar"
_LESSON = "demo-first-lesson"


@pytest.fixture
def database(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    db = tmp_path / "study.sqlite3"
    monkeypatch.setattr(sys, "argv", ["llp-import-catalog", "--database", str(db)])
    assert import_catalog_main() == 0
    return db


def _client(db: Path) -> TestClient:
    return TestClient(create_study_app(db), base_url="http://127.0.0.1")


@pytest.mark.parametrize(
    ("exercise", "answer", "diagnosis", "particle"),
    [
        ("this-is-a-book", " これは　ほんです。 ", "correct", "は"),
        ("this-is-a-book", "これわ本です", "wrong_particle", "は"),
        ("this-is-a-book", "これは本", "missing_desu", "は"),
        ("this-is-a-book", "これは傘です", "incorrect", "は"),
        ("tanaka-bag", "これは田中さんのかばんです", "correct", "の"),
        ("tanaka-bag", "これは田中さんの鞄です", "correct", "の"),
        ("tanaka-bag", "これは田中さん鞄です", "missing_particle", "の"),
        ("tanaka-bag", None, "revealed", "の"),
    ],
)
def test_offline_grammar_through_native_checker(
    database: Path, exercise: str, answer: str | None, diagnosis: str, particle: str
) -> None:
    with _client(database) as client:
        lessons = client.get(f"{_GRAMMAR}/lessons").json()
        assert lessons[0]["id"] == _LESSON and lessons[0]["exercise_count"] == 2
        prompts = client.get(f"{_GRAMMAR}/exercises", params={"lesson_id": _LESSON}).json()
        assert len(prompts) == 2
        prompt = next(item for item in prompts if item["exercise_id"] == exercise)
        assert prompt["required_script"] is None
        assert "accepted_ja" not in prompt
        response = client.post(
            f"{_GRAMMAR}/answer",
            json={
                "lesson_id": _LESSON,
                "rule_id": prompt["rule_id"],
                "exercise_id": exercise,
                "revision": prompt["revision"],
                "answer": answer,
            },
        )
        assert response.status_code == 200
        feedback = response.json()
        assert feedback["diagnosis"] == diagnosis and feedback["particle"] == particle
        assert len(feedback["accepted_ja"]) == 2


def test_an_obsidian_grammar_exercise_can_change_after_import(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "vault" / "Languages" / "RU-JA"
    rules = root / "Grammar"
    lessons = root / "Lessons"
    rules.mkdir(parents=True)
    lessons.mkdir()
    note = rules / "example.md"
    note.write_text(
        """\
---
id: custom-rule
type: grammar
pair: ru-ja
title: Принадлежность
construction_id: noun-no-noun
exercises:
  - id: custom-exercise
    prompt_ru: Книга Мэри.
    before_particle_ja: メアリーさん
    after_particle_ja: [本, ほん]
---
""",
        encoding="utf-8",
    )
    (lessons / "lesson.md").write_text(
        "---\nid: custom-lesson\ntype: lesson\npair: ru-ja\ntitle: Мои упражнения\n"
        "grammar_ids: [custom-rule]\n---\n",
        encoding="utf-8",
    )
    db = tmp_path / "custom.sqlite3"
    monkeypatch.setattr(
        sys,
        "argv",
        ["llp-import-catalog", "--database", str(db), "--vault", str(tmp_path / "vault")],
    )
    assert import_catalog_main() == 0
    with _client(db) as client:
        lessons_json = client.get(f"{_GRAMMAR}/lessons").json()
        assert lessons_json == [
            {"id": "custom-lesson", "title": "Мои упражнения", "exercise_count": 1}
        ]
        (prompt,) = client.get(
            f"{_GRAMMAR}/exercises", params={"lesson_id": "custom-lesson"}
        ).json()
        payload = {
            "lesson_id": "custom-lesson",
            "rule_id": prompt["rule_id"],
            "exercise_id": prompt["exercise_id"],
            "revision": prompt["revision"],
            "answer": "メアリーさんの本",
        }
        assert client.post(f"{_GRAMMAR}/answer", json=payload).json()["diagnosis"] == "correct"
        note.write_text(
            note.read_text(encoding="utf-8").replace(
                "after_particle_ja: [本, ほん]",
                "after_particle_ja: [本, ほん]\n    accepted_ja: [メアリーさんのほん]",
            ),
            encoding="utf-8",
        )
        assert import_catalog_main() == 0
        assert client.post(f"{_GRAMMAR}/answer", json=payload).status_code == 409
        (revised,) = client.get(
            f"{_GRAMMAR}/exercises", params={"lesson_id": "custom-lesson"}
        ).json()
        payload["revision"] = revised["revision"]
        response = client.post(f"{_GRAMMAR}/answer", json=payload).json()
        assert response["diagnosis"] == "incorrect"
        assert response["accepted_ja"] == ["メアリーさんのほん"]


def test_catalog_from_before_grammar_pr_still_opens(
    database: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with closing(sqlite3.connect(database)) as conn, conn:
        (raw,) = conn.execute("SELECT payload FROM active_catalog").fetchone()
        data = json.loads(raw)
        for rule in data["grammar"]:
            del rule["exercises"]
        conn.execute("UPDATE active_catalog SET payload = ?", (json.dumps(data),))

    with _client(database) as client:
        assert client.get(f"{_GRAMMAR}/lessons").json() == []
        assert client.get("/api/study/lessons").json()[0]["word_count"] == 3
        monkeypatch.setattr(sys, "argv", ["llp-import-catalog", "--database", str(database)])
        assert import_catalog_main() == 0
        assert client.get(f"{_GRAMMAR}/lessons").json()[0]["exercise_count"] == 2


@pytest.mark.parametrize(
    ("answer", "diagnosis"),
    [
        (" かわの　みず。 ", "correct"),
        ("川の水", "wrong_script"),
        ("川のみず", "wrong_script"),
        ("kawa no mizu", "incorrect"),
        ("川を水", "wrong_particle"),
        (None, "revealed"),
    ],
)
def test_json_grammar_uses_complete_variants_and_required_script(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, answer: str | None, diagnosis: str
) -> None:
    catalog = Path(__file__).parents[2] / "vaults" / "ru-ja-vault.json"
    db = tmp_path / "study.sqlite3"
    monkeypatch.setattr(
        sys, "argv", ["llp-import-catalog", "--database", str(db), "--catalog", str(catalog)]
    )
    assert import_catalog_main() == 0
    with _client(db) as client:
        prompts = client.get(f"{_GRAMMAR}/exercises", params={"lesson_id": "demo-nature"}).json()
        prompt = next(item for item in prompts if item["exercise_id"] == "river-water")
        assert prompt["required_script"] == "hiragana"
        assert "accepted_ja" not in prompt
        response = client.post(
            f"{_GRAMMAR}/answer",
            json={
                "lesson_id": "demo-nature",
                "rule_id": prompt["rule_id"],
                "exercise_id": prompt["exercise_id"],
                "revision": prompt["revision"],
                "answer": answer,
            },
        )
        assert response.status_code == 200
        assert response.json()["diagnosis"] == diagnosis
        assert response.json()["accepted_ja"] == ["かわのみず"]
