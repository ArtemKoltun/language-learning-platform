from collections.abc import Callable
from datetime import datetime, timedelta
from uuid import UUID

from ..domain import AnswerResult, Phase, Presentation, Progress, Submission, Verdict
from .ports import ReviewPolicy, StudyStore, StudyTransaction


class MissingPresentation(LookupError):
    """This presentation ID was never issued."""


class StalePresentation(ValueError):
    """The presentation no longer matches the current card state."""


class SubmitAnswer:
    def __init__(
        self,
        store: StudyStore,
        policy: ReviewPolicy,
        clock: Callable[[], datetime],
    ) -> None:
        self._store = store
        self._policy = policy
        self._clock = clock

    def execute(self, presentation_id: UUID, submission: Submission) -> AnswerResult:
        with self._store.transaction() as txn:
            card, current, saved = self._load(txn, presentation_id)
            if saved is not None:
                return saved
            now = max(self._clock(), card.presented_at)
            return self._record(txn, card, current, submission, now, submission.grade(card))

    @staticmethod
    def _load(
        txn: StudyTransaction, presentation_id: UUID
    ) -> tuple[Presentation, Progress | None, AnswerResult | None]:
        card = txn.presentation(presentation_id)
        if card is None:
            raise MissingPresentation(presentation_id)
        saved = txn.result(card)
        if saved is not None:
            return card, None, saved
        current = txn.progress_for((card.word_id,)).get(card.word_id)
        version = current.version if current is not None else 0
        if card.closed or card.card_version != version:
            raise StalePresentation(presentation_id)
        return card, current, None

    def _record(
        self,
        txn: StudyTransaction,
        card: Presentation,
        current: Progress | None,
        submission: Submission,
        now: datetime,
        verdict: Verdict,
    ) -> AnswerResult:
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
            card.card_version + 1,
        )
        result = AnswerResult(
            verdict,
            card.example_ja,
            card.allowed_ja,
            progress.due_at,
            progress.phase,
            schedule.first_recall,
            schedule.predicted_retention,
            card.script_mismatch(submission.answer),
        )
        txn.record(card, submission, now, result, progress)
        return result
