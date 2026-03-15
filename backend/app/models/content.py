from typing import Optional

from pydantic import BaseModel


class CreatorInfo(BaseModel):
    id: str
    name: str


class FeedItem(BaseModel):
    content_id: str
    title: str
    category: str
    category_color: str
    creator: CreatorInfo
    image_url: str
    duration_sec: int
    score: float
    reason: str = "category_affinity"


class FeedDebug(BaseModel):
    candidates_generated: int
    after_filtering: int
    latency_ms: float


class FeedResponse(BaseModel):
    user_id: str
    items: list[FeedItem]
    debug: FeedDebug


class AffinityScore(BaseModel):
    category: str
    score: float
    color: str


class RecentEvent(BaseModel):
    event_type: str
    content_id: str
    category: str
    ago_sec: float


class SessionStats(BaseModel):
    items_seen: int = 0
    likes_given: int = 0
    skips: int = 0
    session_duration_sec: float = 0


class AffinityResponse(BaseModel):
    user_id: str
    affinities: list[AffinityScore]
    recent_events: list[RecentEvent]
    session_stats: SessionStats


class ContentItem(BaseModel):
    content_id: str
    creator_id: str
    category: str
    title: str
    description: Optional[str] = None
    hashtags: list[str] = []
    duration_sec: int
    language: str = "es"
    quality_score: float
    image_url: str
