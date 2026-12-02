from collections.abc import Callable
from datetime import datetime, timedelta
from uuid import UUID

from ..domain import AnswerResult, Phase, Progress, Submission, Verdict
from .ports import ReviewPolicy, StudyStore


class MissingPresentation(LookupError):
    """This presentation ID was never issued."""


class StalePresentation(ValueError):
    """The presentation no longer matches the current card state."""


class SubmitAnswer:
    def __init__(
        self, store: StudyStore, policy: ReviewPolicy, clock: Callable[[], datetime]
    ) -> None:
        self._store = store
        self._policy = policy
        self._clock = clock

    def execute(self, presentation_id: UUID, submission: Submission) -> AnswerResult:
        with self._store.transaction() as txn:
            card = txn.presentation(presentation_id)
            if card is None:
                raise MissingPresentation(presentation_id)
            saved = txn.result(card)
            if saved is not None:
                return saved

            current = txn.progress_for((card.word_id,)).get(card.word_id)
            version = current.version if current is not None else 0
            if card.closed or card.card_version != version:
                raise StalePresentation(presentation_id)

            now = max(self._clock(), card.presented_at)
            verdict = submission.grade(card)
            if verdict is Verdict.UNVERIFIED:
                result = AnswerResult(
                    verdict,
                    None,
                    (),
                    current.due_at if current else None,
                    current.phase if current else Phase.UNSEEN,
                )
                txn.record(card, submission, now, result, None)
                return result

            schedule = self._policy.schedule(current, submission, verdict, now)
            progress = Progress(
                schedule.phase,
                schedule.strength,
                now,
                now + timedelta(days=schedule.interval_days),
                version + 1,
            )
            result = AnswerResult(
                verdict,
                card.answer_ja,
                card.accepted_ja,
                progress.due_at,
                progress.phase,
                schedule.first_recall,
                schedule.predicted_retention,
            )
            txn.record(card, submission, now, result, progress)
            return result
