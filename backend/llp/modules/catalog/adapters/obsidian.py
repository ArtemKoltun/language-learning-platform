from pathlib import Path
from typing import cast
from unicodedata import normalize

import yaml
from yaml.nodes import MappingNode, Node, ScalarNode

from llp.modules.grading.public import AnswerScript

from ..application.import_vault import CatalogImportError, CatalogNote
from ..domain import GrammarExercise, GrammarRule, Lesson, Vocabulary

_SECTIONS = (
    ("Vocabulary", "vocabulary"),
    ("Grammar", "grammar"),
    ("Lessons", "lesson"),
)


class _UniqueKeyLoader(yaml.SafeLoader):
    def construct_mapping(self, node: Node, deep: bool = False) -> dict[object, object]:
        if not isinstance(node, MappingNode):
            raise ValueError("expected a YAML mapping")
        seen: set[str] = set()
        for key_node, _ in node.value:
            if not isinstance(key_node, ScalarNode) or key_node.tag != "tag:yaml.org,2002:str":
                raise ValueError("frontmatter property names must be strings")
            if key_node.value in seen:
                raise ValueError(f"duplicate YAML key {key_node.value!r}")
            seen.add(key_node.value)
        return super().construct_mapping(node, deep)


def _read_frontmatter(path: Path) -> dict[str, object]:
    with path.open(encoding="utf-8-sig") as file:
        if file.readline().strip() != "---":
            raise ValueError("expected YAML frontmatter starting with ---")
        lines: list[str] = []
        for line in file:
            if line.strip() == "---":
                break
            lines.append(line)
        else:
            raise ValueError("frontmatter must end with ---")

    metadata: object = yaml.load("".join(lines), Loader=_UniqueKeyLoader)
    if not isinstance(metadata, dict):
        raise ValueError("frontmatter must be a mapping")
    return cast(dict[str, object], metadata)


def _text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a nonempty string")
    return value.strip()


def _texts(metadata: dict[str, object], field: str) -> tuple[str, ...]:
    values = metadata.get(field, [])
    if not isinstance(values, list):
        raise ValueError(f"{field} must be a list of strings")
    return tuple(_text(value, field) for value in values)


def _required_script(metadata: dict[str, object]) -> AnswerScript | None:
    value = metadata.get("required_script")
    return AnswerScript(_text(value, "required_script")) if value is not None else None


def _exercises(metadata: dict[str, object]) -> tuple[GrammarExercise, ...]:
    values = metadata.get("exercises", [])
    if not isinstance(values, list):
        raise ValueError("exercises must be a list of mappings")
    exercises: list[GrammarExercise] = []
    seen: set[str] = set()
    for value in values:
        if not isinstance(value, dict):
            raise ValueError("each grammar exercise must be a mapping")
        entry = cast(dict[str, object], value)
        exercise_id = _text(entry.get("id"), "exercises.id")
        if exercise_id in seen:
            raise ValueError(f"duplicate grammar exercise ID {exercise_id!r}")
        seen.add(exercise_id)
        endings = _texts(entry, "after_particle_ja")
        if not endings:
            raise ValueError(f"exercise {exercise_id!r} must have an after_particle_ja variant")
        exercises.append(
            GrammarExercise(
                exercise_id,
                _text(entry.get("prompt_ru"), "exercises.prompt_ru"),
                _text(entry.get("before_particle_ja"), "exercises.before_particle_ja"),
                endings,
                _texts(entry, "accepted_ja"),
                _required_script(entry),
            )
        )
    return tuple(exercises)


def _material(path: Path, expected_type: str) -> Vocabulary | GrammarRule | Lesson:
    metadata = _read_frontmatter(path)
    if metadata.get("pair") != "ru-ja":
        raise ValueError("pair must be ru-ja")
    if metadata.get("type") != expected_type:
        raise ValueError(f"type must be {expected_type}")
    material_id = _text(metadata.get("id"), "id")

    if expected_type == "vocabulary":
        answer = normalize("NFC", _text(metadata.get("answer_ja"), "answer_ja"))
        alternatives = (normalize("NFC", text) for text in _texts(metadata, "accepted_ja"))
        return Vocabulary(
            id=material_id,
            prompt_ru=_text(metadata.get("prompt_ru"), "prompt_ru"),
            answer_ja=answer,
            accepted_ja=tuple(dict.fromkeys((answer, *alternatives))),
            required_script=_required_script(metadata),
        )

    title = _text(metadata.get("title"), "title")
    if expected_type == "grammar":
        return GrammarRule(
            material_id,
            title,
            _text(metadata.get("construction_id"), "construction_id"),
            _exercises(metadata),
        )

    return Lesson(
        material_id,
        title,
        _texts(metadata, "vocabulary_ids"),
        _texts(metadata, "grammar_ids"),
    )


def _raise_walk_error(error: OSError) -> None:
    raise error


class ObsidianVault:
    def __init__(self, vault_root: Path) -> None:
        self._root = vault_root / "Languages" / "RU-JA"

    def read_notes(self) -> tuple[CatalogNote, ...]:
        if not self._root.is_dir():
            raise CatalogImportError(f"{self._root}: expected the Languages/RU-JA directory")

        notes: list[CatalogNote] = []
        for directory_name, expected_type in _SECTIONS:
            section = self._root / directory_name
            if not section.exists():
                continue
            if not section.is_dir() or section.is_symlink() or section.is_junction():
                raise CatalogImportError(f"{section}: expected a regular material directory")
            try:
                paths = sorted(
                    directory / filename
                    for directory, _, filenames in section.walk(on_error=_raise_walk_error)
                    for filename in filenames
                    if Path(filename).suffix.lower() == ".md"
                )
            except OSError as error:
                raise CatalogImportError(f"{section}: {error}") from error

            for path in paths:
                location = path.relative_to(self._root).as_posix()
                try:
                    if path.is_symlink() or not path.is_file():
                        raise ValueError("expected a regular Markdown file")
                    material = _material(path, expected_type)
                except (OSError, yaml.YAMLError, ValueError, RecursionError) as error:
                    raise CatalogImportError(f"{location}: {error}") from error
                notes.append(CatalogNote(location, material))
        return tuple(notes)
