import json
from dataclasses import dataclass
from enum import StrEnum
from hashlib import sha256
from typing import Protocol

from llp.modules.catalog.public import CatalogReader, CatalogSnapshot, GrammarExercise, GrammarRule
from llp.modules.grading.public import AnswerScript, allowed_spellings, normalize_grammar


class Diagnosis(StrEnum):
    CORRECT = "correct"
    MISSING_PARTICLE = "missing_particle"
    WRONG_PARTICLE = "wrong_particle"
    MISSING_DESU = "missing_desu"
    INCORRECT = "incorrect"
    REVEALED = "revealed"
    WRONG_SCRIPT = "wrong_script"


class GrammarChecker(Protocol):
    def particle(self, construction_id: str) -> str | None: ...

    def check(
        self, construction_id: str, answer: str, before: str, after: tuple[str, ...]
    ) -> Diagnosis: ...


@dataclass(frozen=True, slots=True)
class LessonSummary:
    id: str
    title: str
    exercise_count: int


@dataclass(frozen=True, slots=True)
class Prompt:
    rule_id: str
    exercise_id: str
    rule_title: str
    prompt_ru: str
    revision: str
    required_script: AnswerScript | None = None


@dataclass(frozen=True, slots=True)
class Feedback:
    diagnosis: Diagnosis
    particle: str
    accepted_ja: tuple[str, ...]


class ChangedExercise(ValueError):
    """A previously displayed prompt is no longer current."""


def _prompt(rule: GrammarRule, exercise: GrammarExercise) -> Prompt:
    content: tuple[object, ...] = (
        rule.title,
        rule.construction_id,
        exercise.prompt_ru,
        exercise.before_particle_ja,
        exercise.after_particle_ja,
    )
    if exercise.accepted_ja or exercise.required_script is not None:
        content += (exercise.accepted_ja, exercise.required_script)
    revision = sha256(json.dumps(content, ensure_ascii=False).encode()).hexdigest()
    return Prompt(
        rule.id, exercise.id, rule.title, exercise.prompt_ru, revision, exercise.required_script
    )


class GrammarPractice:
    def __init__(self, catalog: CatalogReader, checker: GrammarChecker) -> None:
        self._catalog = catalog
        self._checker = checker

    def _supported(self, catalog: CatalogSnapshot) -> dict[str, GrammarRule]:
        return {
            rule.id: rule
            for rule in catalog.grammar
            if rule.exercises and self._checker.particle(rule.construction_id) is not None
        }

    def lessons(self) -> tuple[LessonSummary, ...]:
        catalog = self._catalog.load()
        if catalog is None:
            return ()
        rules = self._supported(catalog)
        lessons: list[LessonSummary] = []
        for lesson in catalog.lessons:
            count = sum(
                len(rules[rule_id].exercises) for rule_id in lesson.grammar_ids if rule_id in rules
            )
            if count:
                lessons.append(LessonSummary(lesson.id, lesson.title, count))
        return tuple(lessons)

    def _lesson_rules(self, lesson_id: str) -> tuple[GrammarRule, ...]:
        catalog = self._catalog.load()
        if catalog is None:
            raise LookupError(lesson_id)
        lesson = next((lesson for lesson in catalog.lessons if lesson.id == lesson_id), None)
        if lesson is None:
            raise LookupError(lesson_id)
        rules = self._supported(catalog)
        return tuple(rules[rule_id] for rule_id in lesson.grammar_ids if rule_id in rules)

    def prompts(self, lesson_id: str) -> tuple[Prompt, ...]:
        return tuple(
            _prompt(rule, exercise)
            for rule in self._lesson_rules(lesson_id)
            for exercise in rule.exercises
        )

    def grade(
        self, lesson_id: str, rule_id: str, exercise_id: str, revision: str, answer: str | None
    ) -> Feedback:
        rule = next((rule for rule in self._lesson_rules(lesson_id) if rule.id == rule_id), None)
        if rule is None:
            raise LookupError(rule_id)
        exercise = next((item for item in rule.exercises if item.id == exercise_id), None)
        if exercise is None:
            raise LookupError(exercise_id)
        if _prompt(rule, exercise).revision != revision:
            raise ChangedExercise(exercise_id)

        particle = self._checker.particle(rule.construction_id)
        assert particle is not None
        before = normalize_grammar(exercise.before_particle_ja)
        after = tuple(dict.fromkeys(map(normalize_grammar, exercise.after_particle_ja)))
        variants = (
            tuple(dict.fromkeys(map(normalize_grammar, exercise.accepted_ja)))
            if exercise.accepted_ja
            else tuple(before + particle + item for item in after)
        )
        accepted = allowed_spellings(variants, exercise.required_script)
        if answer is None:
            return Feedback(Diagnosis.REVEALED, particle, accepted)

        written = normalize_grammar(answer)
        if written in accepted:
            return Feedback(Diagnosis.CORRECT, particle, accepted)
        if written in variants:
            return Feedback(Diagnosis.WRONG_SCRIPT, particle, accepted)

        diagnosis = self._checker.check(rule.construction_id, written, before, after)
        if diagnosis is Diagnosis.CORRECT:
            diagnosis = Diagnosis.INCORRECT
        return Feedback(diagnosis, particle, accepted)
