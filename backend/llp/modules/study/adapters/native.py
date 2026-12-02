from datetime import datetime, timedelta

from llp_native import AnswerVerdict, Attempt, CardPhase, CardState, Scheduler

from ..domain import Action, FirstRecall, Phase, Progress, Schedule, Submission, Verdict


class NativeReviewPolicy:
    def __init__(self) -> None:
        self._scheduler = Scheduler()

    def schedule(
        self, progress: Progress | None, submission: Submission, verdict: Verdict, now: datetime
    ) -> Schedule:
        if progress is None:
            state = CardState()
            delay = 0.0
        else:
            state = CardState(CardPhase[progress.phase.name], progress.strength)
            delay = max(now - progress.practiced_at, timedelta()) / timedelta(days=1)

        if submission.action is Action.DONT_KNOW:
            native_verdict = AnswerVerdict.DONT_KNOW
        else:
            native_verdict = AnswerVerdict[verdict.name]

        result = self._scheduler.record_attempt(state, Attempt(native_verdict, elapsed_days=delay))
        if result is None:
            raise ValueError("The scheduler requires a verified attempt")
        return Schedule(
            Phase[result.state.phase.name],
            result.state.strength,
            result.interval_days,
            FirstRecall[result.first_recall.name] if result.first_recall is not None else None,
            result.predicted_retention,
        )
