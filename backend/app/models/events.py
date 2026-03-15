from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class EventType(str, Enum):
    impression = "impression"
    view = "view"
    like = "like"
    share = "share"
    save = "save"
    skip = "skip"
    not_interested = "not_interested"


class EventMetadata(BaseModel):
    watch_duration_ms: Optional[int] = None
    video_duration_ms: Optional[int] = None
    scroll_position: Optional[int] = None
    source: str = "for_you_feed"
    device: str = "web"
    session_id: Optional[str] = None


class Event(BaseModel):
    event_id: str
    user_id: str
    content_id: str
    event_type: EventType
    timestamp: int  # Unix timestamp in milliseconds
    metadata: EventMetadata = Field(default_factory=EventMetadata)


class EventBatch(BaseModel):
    events: list[Event]
