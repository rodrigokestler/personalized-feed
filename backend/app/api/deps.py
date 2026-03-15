from typing import Generator

import redis
from sqlalchemy.orm import Session

from app.config import settings
from app.db.database import SessionLocal

redis_client = redis.from_url(settings.redis_url, decode_responses=True)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_redis() -> redis.Redis:
    return redis_client
