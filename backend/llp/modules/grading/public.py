from dataclasses import dataclass
from typing import Literal, Protocol

type SemanticVerdict = Literal["correct", "incorrect", "unverified"]


@dataclass(frozen=True, slots=True)
class SemanticAssessment:
    verdict: SemanticVerdict
    similarity: float
    explanation_ru: str


class GraderUnavailable(RuntimeError):
    """The configured grader could not produce a usable assessment."""


class SemanticGrader(Protocol):
    def assess(
        self,
        *,
        prompt_ru: str,
        answer: str,
        accepted_ja: tuple[str, ...],
        construction: str | None = None,
    ) -> SemanticAssessment: ...
