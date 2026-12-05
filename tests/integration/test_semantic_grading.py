import json
import sqlite3
import sys
from contextlib import closing
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock
from urllib.request import Request

import pytest
import uvicorn
from fastapi.testclient import TestClient
from llp import bootstrap
from llp.bootstrap import create_study_app, import_catalog_main
from llp.modules.grading import gemini

_PRESENTATIONS = "/api/study/presentations"
_LESSON = {"lesson_id": "demo-first-lesson"}


@pytest.fixture
def database(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "study.sqlite3"
    monkeypatch.setattr(sys, "argv", ["llp-import-catalog", "--database", str(path)])
    assert import_catalog_main() == 0
    return path


def _client(database: Path) -> TestClient:
    app = create_study_app(database, grader=gemini.GeminiGrader("test-key"))
    return TestClient(app, base_url="http://127.0.0.1")


def _answer_url(client: TestClient) -> str:
    card = client.post(_PRESENTATIONS, json=_LESSON).json()
    return f"{_PRESENTATIONS}/{card['id']}/answer"


def _grammar_answer(client: TestClient, answer: str | None) -> dict[str, object]:
    prompts = client.get("/api/grammar/exercises", params=_LESSON).json()
    prompt = next(item for item in prompts if item["exercise_id"] == "this-is-a-book")
    return {
        **_LESSON,
        "rule_id": prompt["rule_id"],
        "exercise_id": prompt["exercise_id"],
        "revision": prompt["revision"],
        "answer": answer,
    }


def _gemini_response(verdict: str = "correct", similarity: float = 0.91) -> BytesIO:
    response = {
        "verdict": verdict,
        "similarity": similarity,
        "explanation_ru": "Короткое объяснение.",
    }
    return BytesIO(
        json.dumps(
            {
                "candidates": [
                    {"finishReason": "STOP", "content": {"parts": [{"text": json.dumps(response)}]}}
                ]
            }
        ).encode()
    )


@pytest.mark.parametrize("use_environment", [False, True])
def test_study_cli_loads_gemini_settings_from_dotenv(
    database: Path, monkeypatch: pytest.MonkeyPatch, use_environment: bool
) -> None:
    monkeypatch.chdir(database.parent)
    (database.parent / ".env").write_text(
        "GEMINI_API_KEY='file-key'\nGEMINI_MODEL=file-model\n", encoding="utf-8-sig"
    )
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    expected = ("file-key", "file-model")
    if use_environment:
        expected = ("env-key", "env-model")
        monkeypatch.setenv("GEMINI_API_KEY", expected[0])
        monkeypatch.setenv("GEMINI_MODEL", expected[1])

    grader = Mock(wraps=gemini.GeminiGrader)
    monkeypatch.setattr(bootstrap, "GeminiGrader", grader)
    monkeypatch.setattr(uvicorn, "run", Mock())
    monkeypatch.setattr(sys, "argv", ["llp-study", "--database", str(database)])

    assert bootstrap.study_main() == 0
    grader.assert_called_once_with(*expected)


def test_exact_and_revealed_answers_do_not_call_gemini(
    database: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def unexpected_call(request: Request, *, timeout: float) -> BytesIO:
        pytest.fail("A local answer must not contact Gemini")

    monkeypatch.setattr(gemini, "urlopen", unexpected_call)
    with _client(database) as client:
        result = client.post(_answer_url(client), json={"action": "answer", "answer": "鞄"}).json()
        assert result["verdict"] == "correct" and result["semantic"] is None
        exercise = "/api/grammar/answer"
        result = client.post(exercise, json=_grammar_answer(client, "これは ほんです。")).json()
        assert result["diagnosis"] == "correct" and result["semantic"] is None
        result = client.post(exercise, json=_grammar_answer(client, None)).json()
        assert result["diagnosis"] == "revealed" and result["semantic"] is None


def test_gemini_assesses_mismatch_and_saved_result_is_reused(
    database: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = []

    def grade(request: Request, *, timeout: float) -> BytesIO:
        assert request.full_url.endswith("/gemini-3.5-flash-lite:generateContent")
        assert request.get_header("X-goog-api-key") == "test-key"
        data = request.data
        assert isinstance(data, bytes)
        body = json.loads(data)
        task = json.loads(body["contents"][0]["parts"][0]["text"])
        calls.append(task)
        # A writer must be able to acquire the SQLite lock during network grading.
        with closing(sqlite3.connect(database, timeout=0, autocommit=True)) as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("ROLLBACK")
        return _gemini_response("incorrect" if task["construction"] else "correct")

    monkeypatch.setattr(gemini, "urlopen", grade)
    with _client(database) as client:
        url = _answer_url(client)
        result = client.post(url, json={"action": "answer", "answer": "バッグ"}).json()
        assert result["verdict"] == "correct" and result["next_due_at"]
        assert result["semantic"]["similarity"] == 0.91
        grammar = client.post(
            "/api/grammar/answer", json=_grammar_answer(client, "これわ本です")
        ).json()
        assert grammar["diagnosis"] == "wrong_particle"
        assert grammar["semantic"]["verdict"] == "incorrect"
    with _client(database) as client:
        assert client.post(url, json={"action": "dont_know"}).json() == result
    assert len(calls) == 2
    assert calls[0]["accepted_ja"] == ["かばん", "鞄"]
    assert "は" in calls[1]["construction"]


def test_invalid_gemini_result_keeps_card_open_for_retry(
    database: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def invalid_result(request: Request, *, timeout: float) -> BytesIO:
        return _gemini_response(similarity=1.5)

    monkeypatch.setattr(gemini, "urlopen", invalid_result)
    with _client(database) as client:
        url = _answer_url(client)
        response = client.post(url, json={"action": "answer", "answer": "バッグ"})
        assert response.status_code == 503
        assert client.get("/api/statistics/daily").json()["attempts"] == 0
        retry = client.post(url, json={"action": "answer", "answer": "かばん"})
        assert retry.json()["verdict"] == "correct"


def test_inconclusive_gemini_assessment_does_not_update_schedule(
    database: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def inconclusive_result(request: Request, *, timeout: float) -> BytesIO:
        return _gemini_response("unverified", 0.4)

    monkeypatch.setattr(gemini, "urlopen", inconclusive_result)
    with _client(database) as client:
        url = _answer_url(client)
        result = client.post(url, json={"action": "answer", "answer": "バッグ"}).json()
        assert result["verdict"] == "unverified"
        assert result["next_due_at"] is None
        assert result["semantic"]["similarity"] == 0.4
        replay = client.post(url, json={"action": "answer", "answer": "かばん"}).json()
        assert replay == result
    with closing(sqlite3.connect(database)) as conn:
        assert conn.execute("SELECT COUNT(*) FROM study_progress").fetchone() == (0,)
