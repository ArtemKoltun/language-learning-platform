from collections.abc import Callable
from typing import Protocol
from uuid import UUID

from ..public import StudyAttemptRecorded


class Outbox(Protocol):
    def pending(self, limit: int) -> tuple[StudyAttemptRecorded, ...]: ...
    def mark_published(self, event_id: UUID) -> None: ...


def publish_pending(outbox: Outbox, publish: Callable[[StudyAttemptRecorded], None]) -> int:
    events = outbox.pending(100)
    for event in events:
        publish(event)
        outbox.mark_published(event.event_id)
    return len(events)
