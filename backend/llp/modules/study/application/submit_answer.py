from collections.abc import Callable
from datetime import datetime, timedelta
from uuid import UUID

from llp.modules.grading.public import SemanticAssessment, SemanticGrader

from ..domain import Action, AnswerResult, Phase, Presentation, Progress, Submission, Verdict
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
        grader: SemanticGrader | None = None,
    ) -> None:
        self._store = store
        self._policy = policy
        self._clock = clock
        self._grader = grader

    def execute(self, presentation_id: UUID, submission: Submission) -> AnswerResult:
        with self._store.transaction() as txn:
            card, current, saved = self._load(txn, presentation_id)
            if saved is not None:
                return saved
            now = max(self._clock(), card.presented_at)
            verdict = submission.grade(card)
            if (
                self._grader is None
                or submission.action is not Action.ANSWER
                or verdict is Verdict.CORRECT
            ):
                return self._record(txn, card, current, submission, now, verdict)

        assert submission.answer is not None
        semantic = self._grader.assess(
            prompt_ru=card.prompt_ru, answer=submission.answer, accepted_ja=card.accepted_ja
        )
        # A concurrent submission may have finished while Gemini was responding.
        with self._store.transaction() as txn:
            card, current, saved = self._load(txn, presentation_id)
            if saved is not None:
                return saved
            return self._record(
                txn, card, current, submission, now, Verdict(semantic.verdict), semantic
            )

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
        semantic: SemanticAssessment | None = None,
    ) -> AnswerResult:
        if verdict is Verdict.UNVERIFIED:
            result = AnswerResult(
                verdict,
                None,
                (),
                current.due_at if current else None,
                current.phase if current else Phase.UNSEEN,
                semantic=semantic,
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
            card.answer_ja,
            card.accepted_ja,
            progress.due_at,
            progress.phase,
            schedule.first_recall,
            schedule.predicted_retention,
            semantic,
        )
        txn.record(card, submission, now, result, progress)
        return result
