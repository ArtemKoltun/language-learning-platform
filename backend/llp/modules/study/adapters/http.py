from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from llp.modules.grading.public import GraderUnavailable, SemanticAssessment

from ..application.select_next import MissingLesson, SelectNext
from ..application.submit_answer import MissingPresentation, StalePresentation, SubmitAnswer
from ..domain import Action, FirstRecall, Phase, Submission, Verdict


class LessonResponse(BaseModel):
    id: str
    title: str
    word_count: int


class SelectRequest(BaseModel):
    lesson_id: str


class PresentationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    lesson_id: str
    word_id: str
    prompt_ru: str
    presented_at: datetime


class _WrittenAnswer(BaseModel):
    action: Literal[Action.ANSWER]
    answer: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4096)]


class _NoAnswer(BaseModel):
    action: Literal[Action.DONT_KNOW, Action.TIMEOUT]
    answer: None = None


type AnswerRequest = Annotated[_WrittenAnswer | _NoAnswer, Field(discriminator="action")]


class AnswerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    verdict: Verdict
    answer_ja: str | None
    accepted_ja: tuple[str, ...]
    next_due_at: datetime | None
    phase: Phase
    first_recall: FirstRecall | None
    predicted_retention: float | None
    semantic: SemanticAssessment | None


def study_router(select: SelectNext, submit: SubmitAnswer) -> APIRouter:
    router = APIRouter(prefix="/api/study")

    @router.get("/lessons")
    def list_lessons() -> list[LessonResponse]:
        return [
            LessonResponse(id=lesson.id, title=lesson.title, word_count=len(lesson.vocabulary_ids))
            for lesson in select.lessons()
        ]

    @router.post(
        "/presentations",
        response_model=PresentationResponse,
        responses={204: {"description": "No cards available"}},
    )
    def present_card(request: SelectRequest) -> PresentationResponse | Response:
        try:
            card = select.execute(request.lesson_id)
        except MissingLesson as error:
            raise HTTPException(status_code=404, detail="Lesson not found") from error
        if card is None:
            return Response(status_code=204)
        return PresentationResponse.model_validate(card)

    @router.post("/presentations/{presentation_id}/answer")
    def submit_answer(presentation_id: UUID, request: AnswerRequest) -> AnswerResponse:
        try:
            result = submit.execute(presentation_id, Submission(request.action, request.answer))
        except MissingPresentation as error:
            raise HTTPException(status_code=404, detail="Presentation not found") from error
        except StalePresentation as error:
            raise HTTPException(
                status_code=409, detail="This card has changed. Request the next presentation."
            ) from error
        except GraderUnavailable as error:
            raise HTTPException(status_code=503, detail="Online grading unavailable") from error
        return AnswerResponse.model_validate(result)

    return router
