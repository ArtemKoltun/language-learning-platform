from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Vocabulary:
    id: str
    prompt_ru: str
    answer_ja: str
    accepted_ja: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class GrammarRule:
    id: str
    title: str
    construction_id: str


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
