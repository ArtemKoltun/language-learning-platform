from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from unicodedata import normalize
from uuid import UUID

from llp.modules.grading.public import AnswerScript, allowed_spellings


class Phase(StrEnum):
    UNSEEN = "unseen"
    LEARNING = "learning"
    REVIEW = "review"
    RELEARNING = "relearning"


class Action(StrEnum):
    ANSWER = "answer"
    DONT_KNOW = "dont_know"
    TIMEOUT = "timeout"


class Verdict(StrEnum):
    CORRECT = "correct"
    INCORRECT = "incorrect"
    UNVERIFIED = "unverified"


class FirstRecall(StrEnum):
    REMEMBERED = "remembered"
    NOT_REMEMBERED = "not_remembered"


@dataclass(frozen=True, slots=True)
class Progress:
    phase: Phase
    strength: float | None
    practiced_at: datetime
    due_at: datetime
    version: int


@dataclass(frozen=True, slots=True)
class Presentation:
    id: UUID
    lesson_id: str
    word_id: str
    prompt_ru: str
    answer_ja: str
    accepted_ja: tuple[str, ...]
    presented_at: datetime
    card_version: int
    closed: bool = False
    required_script: AnswerScript | None = None

    @property
    def allowed_ja(self) -> tuple[str, ...]:
        return allowed_spellings(self.accepted_ja, self.required_script)

    @property
    def example_ja(self) -> str:
        allowed = self.allowed_ja
        return self.answer_ja if self.answer_ja in allowed else allowed[0]

    def script_mismatch(self, answer: str | None) -> AnswerScript | None:
        if answer is None or self.required_script is None:
            return None
        spelling = normalize("NFC", answer.strip())
        if spelling in self.accepted_ja and not self.required_script.matches(spelling):
            return self.required_script
        return None


@dataclass(frozen=True, slots=True)
class Submission:
    action: Action
    answer: str | None = None

    def __post_init__(self) -> None:
        if self.action is Action.ANSWER:
            if self.answer is None or not self.answer.strip():
                raise ValueError("A written submission requires text")
        elif self.answer is not None:
            raise ValueError("Only a written submission can carry text")

    def grade(self, card: Presentation) -> Verdict:
        if self.action is Action.TIMEOUT:
            return Verdict.UNVERIFIED
        if self.answer is not None and normalize("NFC", self.answer.strip()) in card.allowed_ja:
            return Verdict.CORRECT
        return Verdict.INCORRECT


@dataclass(frozen=True, slots=True)
class Schedule:
    phase: Phase
    strength: float | None
    interval_days: float
    first_recall: FirstRecall | None
    predicted_retention: float | None


@dataclass(frozen=True, slots=True)
class AnswerResult:
    verdict: Verdict
    answer_ja: str | None
    accepted_ja: tuple[str, ...]
    next_due_at: datetime | None
    phase: Phase
    first_recall: FirstRecall | None = None
    predicted_retention: float | None = None
    script_mismatch: AnswerScript | None = None
