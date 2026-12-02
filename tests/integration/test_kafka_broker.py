import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from time import monotonic
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from llp.bootstrap import create_study_app, import_catalog_main
from llp.modules.statistics.sqlite import SqliteDailyStatistics
from llp.modules.study.adapters.outbox import SqliteOutbox
from llp.modules.study.application.publish_attempts import publish_pending
from llp.modules.study.public import STUDY_ATTEMPT_TOPIC, StudyAttemptRecorded, Verdict


@pytest.mark.skipif(os.getenv("LLP_KAFKA_E2E") != "1", reason="requires Docker Compose")
def test_recovers_after_real_broker_outage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from llp.kafka_transport import KafkaPublisher, KafkaSubscriber, PublishFailed, encode

    project = f"llp-kafka-test-{uuid4().hex[:8]}"

    def compose(*args: str) -> None:
        subprocess.run(
            ["docker", "compose", "-p", project, "-f", "dev/compose.kafka.yaml", *args],
            check=True,
            timeout=180,
        )

    bootstrap = "127.0.0.1:9092"
    database = tmp_path / "study.sqlite3"
    monkeypatch.setattr(sys, "argv", ["llp-import-catalog", "--database", str(database)])
    assert import_catalog_main() == 0
    now = datetime(2026, 12, 2, 12, tzinfo=UTC)
    app = create_study_app(database, lambda: now)
    try:
        compose("up", "-d", "--wait", "kafka")
        compose(
            "exec",
            "-T",
            "kafka",
            "/opt/kafka/bin/kafka-topics.sh",
            "--bootstrap-server",
            bootstrap,
            "--create",
            "--if-not-exists",
            "--topic",
            STUDY_ATTEMPT_TOPIC,
            "--partitions",
            "1",
            "--replication-factor",
            "1",
        )
        compose("stop", "kafka")

        with TestClient(app, base_url="http://127.0.0.1") as client:
            cards = "/api/study/presentations"
            card = client.post(cards, json={"lesson_id": "demo-first-lesson"}).json()
            answer = client.post(
                f"{cards}/{card['id']}/answer", json={"action": "answer", "answer": "鞄"}
            )
            assert answer.json()["verdict"] == "correct"
            local = client.get("/api/statistics/daily").json()
            assert local["attempts"] == local["correct"] == 1
            assert client.get("/api/statistics/daily?source=kafka").json()["attempts"] == 0

            outbox = SqliteOutbox(database)
            (event,) = outbox.pending(10)
            assert set(json.loads(encode(event))) == {
                "type",
                "event_id",
                "source_id",
                "occurred_at",
                "verdict",
            }
            offline = KafkaPublisher(bootstrap, delivery_timeout=1.5)
            with pytest.raises(PublishFailed):
                publish_pending(outbox, offline.publish)
            assert outbox.pending(10) == (event,)

            compose("up", "-d", "--wait", "kafka")
            publisher = KafkaPublisher(bootstrap)
            assert publish_pending(outbox, publisher.publish) == 1
            assert outbox.pending(10) == ()
            publisher.publish(event)
            publisher.publish(StudyAttemptRecorded(uuid4(), uuid4(), now, Verdict.INCORRECT))

            projection = SqliteDailyStatistics(database)
            consumer = KafkaSubscriber(bootstrap, outbox.source_id)
            try:
                received = 0
                deadline = monotonic() + 30
                while received < 3 and monotonic() < deadline:
                    received += int(consumer.receive(projection.apply))
                assert received == 3
            finally:
                consumer.close()

            kafka = client.get("/api/statistics/daily?source=kafka").json()
            assert kafka == (local | {"source": "kafka"})
    finally:
        compose("down", "--volumes")
