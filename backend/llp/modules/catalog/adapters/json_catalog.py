import json
from pathlib import Path
from typing import Annotated, Literal
from unicodedata import normalize

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from llp.modules.grading.public import AnswerScript

from ..application.import_vault import CatalogImportError, CatalogNote
from ..domain import GrammarExercise, GrammarRule, Lesson, Vocabulary

type _Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class _Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class _Word(_Record):
    id: _Text
    prompt_ru: _Text
    answer_ja: _Text
    accepted_ja: list[_Text] = Field(default_factory=list)
    required_script: Literal["hiragana", "kanji"] | None = None


class _Exercise(_Record):
    id: _Text
    prompt_ru: _Text
    before_particle_ja: _Text
    after_particle_ja: Annotated[list[_Text], Field(min_length=1)]
    accepted_ja: list[_Text] = Field(default_factory=list)
    required_script: Literal["hiragana", "kanji"] | None = None


class _Rule(_Record):
    id: _Text
    title: _Text
    construction_id: _Text
    exercises: list[_Exercise] = Field(default_factory=list)


class _Lesson(_Record):
    id: _Text
    title: _Text
    vocabulary_ids: list[_Text] = Field(default_factory=list)
    grammar_ids: list[_Text] = Field(default_factory=list)


class _Catalog(_Record):
    pair: Literal["ru-ja"]
    vocabulary: list[_Word] = Field(default_factory=list)
    grammar: list[_Rule] = Field(default_factory=list)
    lessons: list[_Lesson]


def _unique_keys(items: list[tuple[str, object]]) -> dict[str, object]:
    mapping: dict[str, object] = {}
    for key, value in items:
        if key in mapping:
            raise ValueError(f"duplicate JSON key {key!r}")
        mapping[key] = value
    return mapping


class JsonCatalog:
    def __init__(self, path: Path) -> None:
        self._path = path

    def read_notes(self) -> tuple[CatalogNote, ...]:
        try:
            with self._path.open(encoding="utf-8-sig") as file:
                data = json.load(file, object_pairs_hook=_unique_keys)
            catalog = _Catalog.model_validate(data)
        except (OSError, ValueError, RecursionError) as error:
            raise CatalogImportError(f"{self._path}: {error}") from error

        notes: list[CatalogNote] = []
        for index, word in enumerate(catalog.vocabulary):
            answer = normalize("NFC", word.answer_ja)
            variants = (normalize("NFC", variant) for variant in word.accepted_ja)
            material = Vocabulary(
                word.id,
                word.prompt_ru,
                answer,
                tuple(dict.fromkeys((answer, *variants))),
                AnswerScript(word.required_script) if word.required_script is not None else None,
            )
            notes.append(CatalogNote(f"{self._path}: vocabulary[{index}]", material))

        for index, rule in enumerate(catalog.grammar):
            location = f"{self._path}: grammar[{index}]"
            exercises: list[GrammarExercise] = []
            seen: set[str] = set()
            for entry in rule.exercises:
                if entry.id in seen:
                    raise CatalogImportError(f"{location}: duplicate exercise ID {entry.id!r}")
                seen.add(entry.id)
                exercises.append(
                    GrammarExercise(
                        entry.id,
                        entry.prompt_ru,
                        entry.before_particle_ja,
                        tuple(entry.after_particle_ja),
                        tuple(entry.accepted_ja),
                        AnswerScript(entry.required_script)
                        if entry.required_script is not None
                        else None,
                    )
                )
            notes.append(
                CatalogNote(
                    location,
                    GrammarRule(rule.id, rule.title, rule.construction_id, tuple(exercises)),
                )
            )

        for index, lesson in enumerate(catalog.lessons):
            notes.append(
                CatalogNote(
                    f"{self._path}: lessons[{index}]",
                    Lesson(
                        lesson.id,
                        lesson.title,
                        tuple(lesson.vocabulary_ids),
                        tuple(lesson.grammar_ids),
                    ),
                )
            )
        return tuple(notes)
