from typing import Annotated

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, StringConstraints

from llp.modules.grading.public import GraderUnavailable

from .practice import ChangedExercise, Feedback, GrammarPractice, LessonSummary, Prompt


class GrammarAnswer(BaseModel):
    lesson_id: str
    rule_id: str
    exercise_id: str
    revision: str
    answer: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4096)]
        | None
    )


def grammar_router(practice: GrammarPractice) -> APIRouter:
    router = APIRouter(prefix="/api/grammar")

    @router.get("/lessons")
    def lessons() -> tuple[LessonSummary, ...]:
        return practice.lessons()

    @router.get("/exercises")
    def exercises(lesson_id: str) -> tuple[Prompt, ...]:
        try:
            return practice.prompts(lesson_id)
        except LookupError as error:
            raise HTTPException(status_code=404, detail="Lesson not found") from error

    @router.post("/answer")
    def grade(request: GrammarAnswer) -> Feedback:
        try:
            return practice.grade(
                request.lesson_id,
                request.rule_id,
                request.exercise_id,
                request.revision,
                request.answer,
            )
        except LookupError as error:
            raise HTTPException(status_code=404, detail="Exercise not found") from error
        except ChangedExercise as error:
            raise HTTPException(status_code=409, detail="The exercise has changed") from error
        except GraderUnavailable as error:
            raise HTTPException(status_code=503, detail="Online grading unavailable") from error

    return router
