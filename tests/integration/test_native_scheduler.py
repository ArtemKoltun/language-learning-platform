import pytest
from llp_native import (
    AnswerVerdict,
    Attempt,
    CardPhase,
    CardState,
    FirstRecall,
    MemoryModel,
    Scheduler,
)


def test_native_scheduler_round_trip() -> None:
    scheduler = Scheduler()
    initial = scheduler.record_attempt(CardState(), Attempt(AnswerVerdict.CORRECT))
    assert initial is not None
    assert initial.first_recall is FirstRecall.REMEMBERED
    assert initial.state.phase is CardPhase.REVIEW
    assert initial.state.strength == 1.0
    assert initial.interval_days == pytest.approx(1.9052833988603048)

    failed = scheduler.record_attempt(
        initial.state, Attempt(AnswerVerdict.DONT_KNOW, elapsed_days=initial.interval_days)
    )
    assert failed is not None
    assert failed.state.phase is CardPhase.RELEARNING
    assert failed.predicted_retention == pytest.approx(0.9)
    assert failed.state.strength == pytest.approx(0.55)
    assert failed.first_recall is None


def test_native_scheduler_translates_optional_and_invalid_inputs() -> None:
    scheduler = Scheduler()
    assert scheduler.record_attempt(CardState(), Attempt(AnswerVerdict.UNVERIFIED)) is None
    with pytest.raises(ValueError, match="between a and a"):
        MemoryModel().interval_days(strength=0.0, target_retention=1.0)
