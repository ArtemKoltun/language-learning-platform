import json
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import asdict
from pathlib import Path
from typing import NotRequired, TypedDict, cast

from llp.modules.grading.public import AnswerScript

from ..domain import CatalogSnapshot, GrammarExercise, GrammarRule, Lesson, Vocabulary


class _StoredVocabulary(TypedDict):
    id: str
    prompt_ru: str
    answer_ja: str
    accepted_ja: list[str]
    required_script: NotRequired[str | None]


class _StoredLesson(TypedDict):
    id: str
    title: str
    vocabulary_ids: list[str]
    grammar_ids: list[str]


class _StoredExercise(TypedDict):
    id: str
    prompt_ru: str
    before_particle_ja: str
    after_particle_ja: list[str]
    accepted_ja: NotRequired[list[str]]
    required_script: NotRequired[str | None]


class _StoredRule(TypedDict):
    id: str
    title: str
    construction_id: str
    exercises: NotRequired[list[_StoredExercise]]


class _StoredSnapshot(TypedDict):
    vocabulary: list[_StoredVocabulary]
    grammar: list[_StoredRule]
    lessons: list[_StoredLesson]


_CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS active_catalog (
    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
    payload TEXT NOT NULL
)
"""


class SqliteCatalog:
    def __init__(self, path: Path) -> None:
        self._path = path

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        with closing(sqlite3.connect(self._path, autocommit=True)) as conn:
            conn.execute(_CREATE_TABLE)
            yield conn

    def replace(self, snapshot: CatalogSnapshot) -> None:
        payload = json.dumps(asdict(snapshot), ensure_ascii=False, separators=(",", ":"))
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO active_catalog (singleton, payload) VALUES (1, ?)
                ON CONFLICT (singleton) DO UPDATE SET payload = excluded.payload
                """,
                (payload,),
            )

    def load(self) -> CatalogSnapshot | None:
        with self._connect() as conn:
            row = conn.execute("SELECT payload FROM active_catalog WHERE singleton = 1").fetchone()
        if row is None:
            return None

        data = cast(_StoredSnapshot, json.loads(row[0]))
        return CatalogSnapshot(
            vocabulary=tuple(
                Vocabulary(
                    item["id"],
                    item["prompt_ru"],
                    item["answer_ja"],
                    tuple(item["accepted_ja"]),
                    AnswerScript(script) if (script := item.get("required_script")) else None,
                )
                for item in data["vocabulary"]
            ),
            grammar=tuple(
                GrammarRule(
                    rule["id"],
                    rule["title"],
                    rule["construction_id"],
                    tuple(
                        GrammarExercise(
                            exercise["id"],
                            exercise["prompt_ru"],
                            exercise["before_particle_ja"],
                            tuple(exercise["after_particle_ja"]),
                            tuple(exercise.get("accepted_ja", ())),
                            AnswerScript(script)
                            if (script := exercise.get("required_script"))
                            else None,
                        )
                        for exercise in rule.get("exercises", [])
                    ),
                )
                for rule in data["grammar"]
            ),
            lessons=tuple(
                Lesson(
                    item["id"],
                    item["title"],
                    tuple(item["vocabulary_ids"]),
                    tuple(item["grammar_ids"]),
                )
                for item in data["lessons"]
            ),
        )
