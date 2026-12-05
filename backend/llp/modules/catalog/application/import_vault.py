"""Validate one complete catalog before replacing the active snapshot."""

from dataclasses import dataclass
from typing import Protocol

from llp.modules.grading.public import allowed_spellings, normalize_grammar

from ..domain import CatalogSnapshot, GrammarRule, Lesson, Vocabulary


class CatalogImportError(ValueError):
    """The supplied catalog cannot be activated."""


@dataclass(frozen=True, slots=True)
class CatalogNote:
    location: str
    material: Vocabulary | GrammarRule | Lesson


class CatalogSource(Protocol):
    def read_notes(self) -> tuple[CatalogNote, ...]: ...


class CatalogWriter(Protocol):
    def replace(self, snapshot: CatalogSnapshot) -> None: ...


def import_catalog(source: CatalogSource, writer: CatalogWriter) -> CatalogSnapshot:
    notes_by_id: dict[str, CatalogNote] = {}
    vocabulary: list[Vocabulary] = []
    grammar: list[GrammarRule] = []
    lessons: list[Lesson] = []

    for note in source.read_notes():
        material = note.material
        previous = notes_by_id.get(material.id)
        if previous is not None:
            raise CatalogImportError(
                f"{note.location}: duplicate ID {material.id!r}; first seen in {previous.location}"
            )
        notes_by_id[material.id] = note
        if isinstance(material, Vocabulary):
            if not allowed_spellings(material.accepted_ja, material.required_script):
                raise CatalogImportError(f"{note.location}: no answer matches required_script")
            vocabulary.append(material)
        elif isinstance(material, GrammarRule):
            for exercise in material.exercises:
                variants = tuple(map(normalize_grammar, exercise.accepted_ja))
                if variants and not all(variants):
                    raise CatalogImportError(
                        f"{note.location}: empty accepted_ja variant for {exercise.id!r}"
                    )
                if exercise.required_script is not None and not allowed_spellings(
                    variants, exercise.required_script
                ):
                    raise CatalogImportError(
                        f"{note.location}: {exercise.id!r} requires an accepted_ja variant "
                        "matching required_script"
                    )
            grammar.append(material)
        else:
            lessons.append(material)

    if not lessons:
        raise CatalogImportError("The catalog must contain at least one lesson")

    for lesson in lessons:
        location = notes_by_id[lesson.id].location
        if not (lesson.vocabulary_ids or lesson.grammar_ids):
            raise CatalogImportError(f"{location}: the lesson must reference some material")
        for field, references, expected_type in (
            ("vocabulary_ids", lesson.vocabulary_ids, Vocabulary),
            ("grammar_ids", lesson.grammar_ids, GrammarRule),
        ):
            seen: set[str] = set()
            for reference in references:
                target = notes_by_id.get(reference)
                if target is None or not isinstance(target.material, expected_type):
                    raise CatalogImportError(
                        f"{location}: {field} has invalid reference {reference!r}"
                    )
                if reference in seen:
                    raise CatalogImportError(f"{location}: {field} repeats {reference!r}")
                seen.add(reference)

    snapshot = CatalogSnapshot(tuple(vocabulary), tuple(grammar), tuple(lessons))
    writer.replace(snapshot)
    return snapshot
