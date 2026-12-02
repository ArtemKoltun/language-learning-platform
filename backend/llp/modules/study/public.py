"""Published study event and journal read contract."""

from dataclasses import dataclass
from datetime import date, datetime
from typing import Protocol
from uuid import UUID

from .domain import Verdict

STUDY_ATTEMPT_TOPIC = "study.attempt-recorded.v1"

__all__ = ["STUDY_ATTEMPT_TOPIC", "AttemptJournal", "StudyAttemptRecorded", "Verdict"]


@dataclass(frozen=True, slots=True)
class StudyAttemptRecorded:
    event_id: UUID
    source_id: UUID
    occurred_at: datetime
    verdict: Verdict


class AttemptJournal(Protocol):
    def counts_for_day(self, day: date) -> dict[Verdict, int]: ...
