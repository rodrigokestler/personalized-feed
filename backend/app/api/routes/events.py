import json
import logging

from fastapi import APIRouter, BackgroundTasks, Depends
from kafka import KafkaProducer
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.config import settings
from app.models.events import EventBatch

logger = logging.getLogger(__name__)
router = APIRouter()

_producer: KafkaProducer | None = None


def get_kafka_producer() -> KafkaProducer | None:
    global _producer
    if _producer is None:
        try:
            _producer = KafkaProducer(
                bootstrap_servers=settings.kafka_bootstrap_servers,
                value_serializer=lambda v: json.dumps(v).encode("utf-8"),
                key_serializer=lambda k: k.encode("utf-8") if k else None,
            )
        except Exception as e:
            logger.warning(f"Could not connect to Kafka: {e}")
    return _producer


def publish_events_to_kafka(events: list[dict]) -> None:
    producer = get_kafka_producer()
    if producer is None:
        logger.warning("Kafka producer unavailable. Events dropped.")
        return

    for event in events:
        producer.send(
            "user_interactions",
            key=event.get("user_id"),
            value=event,
        )
    producer.flush()


def _lookup_category(db: Session, content_id: str) -> str:
    from app.db.models import Content

    result = db.query(Content.category).filter(Content.content_id == content_id).first()
    return result[0] if result else "unknown"


@router.post("/events/batch")
async def receive_events(
    batch: EventBatch,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    # Enrich events with category before publishing
    events = []
    for event in batch.events:
        event_dict = event.model_dump()
        if "category" not in event_dict or not event_dict.get("category"):
            event_dict["category"] = _lookup_category(db, event.content_id)
        events.append(event_dict)

    # Publish to Kafka in background (respond 200 immediately)
    background_tasks.add_task(publish_events_to_kafka, events)

    return {"received": len(events)}
