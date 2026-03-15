"""
Kafka consumer that reads user interaction events and updates Redis features in real time.

Also persists raw events to PostgreSQL for future model retraining.
"""

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from kafka import KafkaConsumer
from sqlalchemy.orm import Session

from app.config import settings
from app.core.feature_store import FeatureStore
from app.db.database import SessionLocal
from app.db.models import Interaction


def get_content_category(db: Session, content_id: str) -> str:
    """Look up content category from DB. Cache could be added here."""
    from app.db.models import Content

    result = db.query(Content.category).filter(Content.content_id == content_id).first()
    return result[0] if result else "unknown"


def persist_event(db: Session, event: dict) -> None:
    """Store raw event in PostgreSQL for future retraining."""
    metadata = event.get("metadata", {})
    interaction = Interaction(
        user_id=event["user_id"],
        content_id=event["content_id"],
        category=event.get("category", "unknown"),
        event_type=event["event_type"],
        watch_pct=None,
        watch_duration_ms=metadata.get("watch_duration_ms"),
        did_like=event["event_type"] == "like",
        did_share=event["event_type"] == "share",
        did_skip=event["event_type"] == "skip",
    )
    db.add(interaction)


def run_consumer() -> None:
    print("Iniciando Kafka event consumer...")
    print(f"  Bootstrap servers: {settings.kafka_bootstrap_servers}")

    # Retry connection to Kafka
    consumer = None
    for attempt in range(30):
        try:
            consumer = KafkaConsumer(
                "user_interactions",
                bootstrap_servers=settings.kafka_bootstrap_servers,
                group_id="feature_updater",
                value_deserializer=lambda m: json.loads(m.decode("utf-8")),
                auto_offset_reset="latest",
                enable_auto_commit=True,
                auto_commit_interval_ms=5000,
            )
            print("  Conectado a Kafka.")
            break
        except Exception as e:
            print(f"  Intento {attempt + 1}/30: esperando Kafka... ({e})")
            time.sleep(2)

    if consumer is None:
        print("ERROR: No se pudo conectar a Kafka.")
        return

    fs = FeatureStore()
    db = SessionLocal()
    batch_count = 0

    try:
        for message in consumer:
            event = message.value

            user_id = event.get("user_id")
            content_id = event.get("content_id")
            event_type = event.get("event_type")

            if not all([user_id, content_id, event_type]):
                continue

            # Get category (from event or DB lookup)
            category = event.get("category")
            if not category:
                category = get_content_category(db, content_id)
                event["category"] = category

            # Update Redis features in real time
            fs.process_event(
                user_id=user_id,
                content_id=content_id,
                event_type=event_type,
                category=category,
                metadata=event.get("metadata", {}),
            )

            # Persist to PostgreSQL
            persist_event(db, event)
            batch_count += 1

            # Commit DB in batches
            if batch_count >= 50:
                db.commit()
                batch_count = 0

    except KeyboardInterrupt:
        print("\nConsumer detenido.")
    finally:
        if batch_count > 0:
            db.commit()
        db.close()
        consumer.close()


if __name__ == "__main__":
    run_consumer()
