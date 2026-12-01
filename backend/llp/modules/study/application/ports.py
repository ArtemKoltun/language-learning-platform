from contextlib import AbstractContextManager
from datetime import datetime
from typing import Protocol
from uuid import UUID

from ..domain import AnswerResult, Presentation, Progress, Schedule, Submission, Verdict


class ReviewPolicy(Protocol):
    def schedule(
        self, progress: Progress | None, submission: Submission, verdict: Verdict, now: datetime
    ) -> Schedule: ...


class StudyTransaction(Protocol):
    def progress_for(self, word_ids: tuple[str, ...]) -> dict[str, Progress]: ...
    def open_presentation(self, lesson_id: str) -> Presentation | None: ...
    def presentation(self, presentation_id: UUID) -> Presentation | None: ...
    def new_words_since(self, since: datetime) -> set[str]: ...
    def issue(self, presentation: Presentation) -> None: ...
    def close(self, presentation_id: UUID) -> None: ...
    def result(self, card: Presentation) -> AnswerResult | None: ...
    def record(
        self,
        card: Presentation,
        submission: Submission,
        answered_at: datetime,
        result: AnswerResult,
        progress: Progress | None,
    ) -> None: ...


class StudyStore(Protocol):
    def transaction(self) -> AbstractContextManager[StudyTransaction]: ...
