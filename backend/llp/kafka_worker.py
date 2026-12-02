"""Run the optional Kafka publisher or statistics subscriber."""

import argparse
import sys
from pathlib import Path
from time import sleep

from llp.modules.statistics.sqlite import SqliteDailyStatistics
from llp.modules.study.adapters.outbox import SqliteOutbox
from llp.modules.study.adapters.sqlite import SqliteStudy
from llp.modules.study.application.publish_attempts import publish_pending


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Publish attempts or build the Kafka daily summary"
    )
    parser.add_argument("role", choices=["publish", "consume"])
    parser.add_argument("--database", type=Path, required=True, help="Local SQLite database path")
    parser.add_argument("--bootstrap-servers", default="127.0.0.1:9092")
    args = parser.parse_args()

    try:
        from .kafka_transport import KafkaPublisher, KafkaSubscriber, PublishFailed
    except ModuleNotFoundError as error:
        if error.name != "confluent_kafka":
            raise
        parser.error("install Kafka support with poetry install --extras kafka")

    SqliteStudy(args.database)
    outbox = SqliteOutbox(args.database)
    try:
        if args.role == "publish":
            publisher = KafkaPublisher(args.bootstrap_servers)
            while True:
                try:
                    if not publish_pending(outbox, publisher.publish):
                        sleep(1)
                except PublishFailed as error:
                    print(f"Kafka delivery will be retried: {error}", file=sys.stderr)
                    sleep(1)
        else:
            projection = SqliteDailyStatistics(args.database)
            subscriber = KafkaSubscriber(args.bootstrap_servers, outbox.source_id)
            try:
                while True:
                    subscriber.receive(projection.apply)
            finally:
                subscriber.close()
    except KeyboardInterrupt:
        return 0
