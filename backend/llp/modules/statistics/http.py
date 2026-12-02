from collections.abc import Callable
from datetime import date
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

from llp.modules.study.public import AttemptJournal, Verdict


class DailySummary(BaseModel):
    day: date
    source: Literal["local", "kafka"]
    attempts: int
    correct: int
    incorrect: int
    unverified: int


def statistics_router(
    journal: AttemptJournal,
    projected_counts: Callable[[date], dict[Verdict, int]],
    today: Callable[[], date],
) -> APIRouter:
    router = APIRouter(prefix="/api/statistics")

    @router.get("/daily")
    def daily(day: date | None = None, source: Literal["local", "kafka"] = "local") -> DailySummary:
        day = day if day is not None else today()
        counts = journal.counts_for_day(day) if source == "local" else projected_counts(day)
        return DailySummary(
            day=day,
            source=source,
            attempts=sum(counts.values()),
            correct=counts.get(Verdict.CORRECT, 0),
            incorrect=counts.get(Verdict.INCORRECT, 0),
            unverified=counts.get(Verdict.UNVERIFIED, 0),
        )

    return router
