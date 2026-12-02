"""Transport for the versioned study attempt event."""

from collections.abc import Callable
from typing import Literal
from uuid import UUID

from confluent_kafka import Consumer, KafkaError, KafkaException, Message, Producer
from pydantic import AwareDatetime, BaseModel, ConfigDict

from llp.modules.study.public import STUDY_ATTEMPT_TOPIC, StudyAttemptRecorded, Verdict


class PublishFailed(RuntimeError):
    """Kafka did not acknowledge publication."""


class _AttemptMessage(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    type: Literal["StudyAttemptRecorded.v1"]
    event_id: UUID
    source_id: UUID
    occurred_at: AwareDatetime
    verdict: Verdict


def encode(event: StudyAttemptRecorded) -> bytes:
    return (
        _AttemptMessage(
            type="StudyAttemptRecorded.v1",
            event_id=event.event_id,
            source_id=event.source_id,
            occurred_at=event.occurred_at,
            verdict=event.verdict,
        )
        .model_dump_json()
        .encode()
    )


def decode(value: bytes) -> StudyAttemptRecorded:
    data = _AttemptMessage.model_validate_json(value)
    return StudyAttemptRecorded(data.event_id, data.source_id, data.occurred_at, data.verdict)


class KafkaPublisher:
    def __init__(self, bootstrap_servers: str, *, delivery_timeout: float = 5.0) -> None:
        self._delivery_timeout = delivery_timeout
        self._producer = Producer(
            {
                "bootstrap.servers": bootstrap_servers,
                "enable.idempotence": True,
                "message.timeout.ms": int(delivery_timeout * 1000),
            }
        )

    def publish(self, event: StudyAttemptRecorded) -> None:
        delivery: list[KafkaError | None] = []

        def acknowledge(error: KafkaError | None, _message: Message) -> None:
            delivery.append(error)

        self._producer.produce(
            STUDY_ATTEMPT_TOPIC,
            key=str(event.source_id).encode(),
            value=encode(event),
            on_delivery=acknowledge,
        )
        self._producer.flush(self._delivery_timeout + 1)
        if not delivery:
            raise PublishFailed("Timed out waiting for broker acknowledgement")
        if delivery[0] is not None:
            raise PublishFailed(str(delivery[0]))


class KafkaSubscriber:
    def __init__(self, bootstrap_servers: str, source_id: UUID) -> None:
        self._source_id = source_id
        self._consumer = Consumer(
            {
                "bootstrap.servers": bootstrap_servers,
                "group.id": f"llp-statistics-v1-{source_id}",
                "auto.offset.reset": "earliest",
                "enable.auto.commit": False,
                "enable.auto.offset.store": False,
            }
        )
        self._consumer.subscribe([STUDY_ATTEMPT_TOPIC])

    def receive(
        self, project: Callable[[StudyAttemptRecorded], bool], *, timeout: float = 1.0
    ) -> bool:
        message = self._consumer.poll(timeout)
        if message is None:
            return False
        error = message.error()
        if error is not None:
            if error.fatal():
                raise KafkaException(error)
            return False

        value = message.value()
        if value is None:
            raise ValueError("Missing Kafka attempt payload")
        event = decode(value)
        if event.source_id == self._source_id:
            project(event)
        offsets = self._consumer.commit(message=message, asynchronous=False)
        if offsets is None or any(offset.error is not None for offset in offsets):
            raise RuntimeError("Kafka did not commit the consumer offset")
        return True

    def close(self) -> None:
        self._consumer.close()
