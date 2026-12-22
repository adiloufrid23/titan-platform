"""Rejoue la DLQ vers le topic d'origine, après correction de la cause (voir RB-06).

    python -m processor.replay_dlq            # simulation : affiche seulement
    python -m processor.replay_dlq --apply    # rejoue

Sans danger pour les comptes : le règlement est idempotent. S'arrête à la fin du topic
tel qu'il était au lancement, donc un message qui échoue à nouveau ne tourne pas en boucle."""

import argparse
import os

from confluent_kafka import Consumer, Producer, TopicPartition

from .main import TOPIC_DLQ, TOPIC_IN


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    conf = {"bootstrap.servers": os.environ["KAFKA_BOOTSTRAP"]}
    consumer = Consumer({**conf, "group.id": "titan-dlq-replay", "enable.auto.commit": False,
                         "auto.offset.reset": "earliest"})
    producer = Producer({**conf, "acks": "all"})
    done = 0
    try:
        for partition in consumer.list_topics(TOPIC_DLQ, 10).topics[TOPIC_DLQ].partitions:
            tp = TopicPartition(TOPIC_DLQ, partition)
            low, high = consumer.get_watermark_offsets(tp, timeout=10)
            committed = consumer.committed([tp], timeout=10)[0].offset
            position = max(low, committed)
            if position >= high:
                continue
            consumer.assign([TopicPartition(TOPIC_DLQ, partition, position)])
            while position < high:
                msg = consumer.poll(10)
                if msg is None or msg.error():
                    raise SystemExit(f"lecture interrompue, partition {partition} : {msg and msg.error()}")
                position = msg.offset() + 1
                done += 1
                headers = dict(msg.headers() or [])
                print(f"{partition}/{msg.offset()} {headers.get('error', b'').decode()[:100]}")
                if args.apply:
                    producer.produce(TOPIC_IN, msg.value(), msg.key())
            if args.apply:
                if producer.flush(30):
                    raise SystemExit("publication incomplète, offsets non validés")
                consumer.commit(offsets=[TopicPartition(TOPIC_DLQ, partition, high)], asynchronous=False)
    finally:
        consumer.close()
    print(f"{done} message(s) {'rejoué(s)' if args.apply else 'à rejouer (simulation)'}")


if __name__ == "__main__":
    main()
