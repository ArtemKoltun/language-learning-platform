from dataclasses import dataclass

from llp.modules.grading.public import AnswerScript


@dataclass(frozen=True, slots=True)
class Vocabulary:
    id: str
    prompt_ru: str
    answer_ja: str
    accepted_ja: tuple[str, ...]
    required_script: AnswerScript | None = None


@dataclass(frozen=True, slots=True)
class GrammarExercise:
    id: str
    prompt_ru: str
    before_particle_ja: str
    after_particle_ja: tuple[str, ...]
    accepted_ja: tuple[str, ...] = ()
    required_script: AnswerScript | None = None


@dataclass(frozen=True, slots=True)
class GrammarRule:
    id: str
    title: str
    construction_id: str
    exercises: tuple[GrammarExercise, ...] = ()


@dataclass(frozen=True, slots=True)
class Lesson:
    id: str
    title: str
    vocabulary_ids: tuple[str, ...]
    grammar_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class CatalogSnapshot:
    vocabulary: tuple[Vocabulary, ...]
    grammar: tuple[GrammarRule, ...]
    lessons: tuple[Lesson, ...]
