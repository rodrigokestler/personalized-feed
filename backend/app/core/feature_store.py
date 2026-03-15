"""
Feature Store Online (Redis).

Manages real-time user and item features used by the recommendation pipeline.
All reads use Redis pipelines for single-roundtrip latency.
"""

import json
from typing import Optional

import redis

from app.config import settings

CATEGORY_IDS = [
    "cocina", "tech", "fitness", "humor", "musica", "viajes",
    "gaming", "moda", "ciencia", "deportes", "arte", "finanzas",
]

CATEGORY_COLORS = {
    "cocina": "#FF6B35", "tech": "#4ECDC4", "fitness": "#45B7D1",
    "humor": "#FFA07A", "musica": "#DDA0DD", "viajes": "#98D8C8",
    "gaming": "#7B68EE", "moda": "#FFB6C1", "ciencia": "#87CEEB",
    "deportes": "#90EE90", "arte": "#DEB887", "finanzas": "#FFD700",
}

# Signal weights for category affinity updates
AFFINITY_WEIGHTS = {
    "like": 1.0,
    "share": 1.5,
    "save": 1.0,
    "skip": -0.3,
    "not_interested": -2.0,
}


class FeatureStore:
    def __init__(self, redis_client: Optional[redis.Redis] = None):
        if redis_client:
            self.r = redis_client
        else:
            self.r = redis.from_url(settings.redis_url, decode_responses=True)

    # ─── Write operations (called by event consumer) ─────────────

    def process_event(
        self,
        user_id: str,
        content_id: str,
        event_type: str,
        category: str,
        metadata: Optional[dict] = None,
    ) -> None:
        metadata = metadata or {}
        pipe = self.r.pipeline()

        # Update 24h counters
        counter_key = f"user:{user_id}:counts_24h"
        pipe.hincrby(counter_key, f"{event_type}s", 1)
        pipe.expire(counter_key, 86400)  # 24h TTL

        # Update category affinity
        if event_type in AFFINITY_WEIGHTS:
            weight = AFFINITY_WEIGHTS[event_type]
            pipe.zincrby(f"user:{user_id}:category_affinity", weight, category)

        # Update item global stats
        pipe.hincrby(f"item:{content_id}:stats", f"{event_type}_count", 1)

        # Event-specific updates
        if event_type == "view":
            # Track recent views
            pipe.lpush(f"user:{user_id}:recent_views", content_id)
            pipe.ltrim(f"user:{user_id}:recent_views", 0, 199)

            # Update moving average watch percentage
            watch_duration = metadata.get("watch_duration_ms", 0)
            video_duration = metadata.get("video_duration_ms", 1)
            if video_duration > 0:
                watch_pct = min(1.0, watch_duration / video_duration)
                self._update_moving_avg(
                    pipe, f"user:{user_id}:avg_watch_pct", watch_pct
                )

        elif event_type == "skip":
            pipe.zincrby(f"user:{user_id}:skip_categories", 1, category)

        # Store recent event for debug panel
        event_record = json.dumps({
            "event_type": event_type,
            "content_id": content_id,
            "category": category,
            "timestamp": metadata.get("timestamp", 0),
        })
        pipe.lpush(f"user:{user_id}:recent_events", event_record)
        pipe.ltrim(f"user:{user_id}:recent_events", 0, 49)

        pipe.execute()

    def _update_moving_avg(
        self, pipe: redis.client.Pipeline, key: str, new_value: float, alpha: float = 0.1
    ) -> None:
        # We need current value outside pipeline for computation
        current = self.r.get(key)
        if current is None:
            pipe.set(key, str(new_value))
        else:
            updated = alpha * new_value + (1 - alpha) * float(current)
            pipe.set(key, str(round(updated, 4)))

    # ─── Bulk write (for warmup) ─────────────────────────────────

    def set_category_affinities(
        self, user_id: str, affinities: dict[str, float]
    ) -> None:
        key = f"user:{user_id}:category_affinity"
        pipe = self.r.pipeline()
        pipe.delete(key)
        for category, score in affinities.items():
            pipe.zadd(key, {category: score})
        pipe.execute()

    def set_user_embedding(self, user_id: str, embedding: list[float]) -> None:
        self.r.set(
            f"user:{user_id}:embedding",
            json.dumps(embedding),
        )

    def set_item_stats(self, content_id: str, stats: dict[str, int]) -> None:
        key = f"item:{content_id}:stats"
        if stats:
            self.r.hset(key, mapping=stats)

    def set_user_counts(self, user_id: str, counts: dict[str, int]) -> None:
        key = f"user:{user_id}:counts_24h"
        if counts:
            self.r.hset(key, mapping=counts)
            self.r.expire(key, 86400)

    def set_avg_watch_pct(self, user_id: str, value: float) -> None:
        self.r.set(f"user:{user_id}:avg_watch_pct", str(round(value, 4)))

    # ─── Read operations (called by recommender / API) ───────────

    def get_user_features(self, user_id: str) -> dict:
        pipe = self.r.pipeline()
        pipe.hgetall(f"user:{user_id}:counts_24h")
        pipe.lrange(f"user:{user_id}:recent_views", 0, 199)
        pipe.get(f"user:{user_id}:avg_watch_pct")
        pipe.zrevrangebyscore(
            f"user:{user_id}:category_affinity", "+inf", "-inf", withscores=True
        )
        pipe.get(f"user:{user_id}:embedding")

        results = pipe.execute()

        affinities = {cat: score for cat, score in results[3]}
        embedding_raw = results[4]

        return {
            "counts_24h": results[0] or {},
            "recent_views": results[1] or [],
            "avg_watch_pct": float(results[2]) if results[2] else 0.5,
            "category_affinity": affinities,
            "embedding": (
                json.loads(embedding_raw) if embedding_raw else None
            ),
        }

    def get_category_affinities(self, user_id: str) -> list[dict]:
        scores = self.r.zrevrangebyscore(
            f"user:{user_id}:category_affinity", "+inf", "-inf", withscores=True
        )
        return [
            {
                "category": cat,
                "score": round(score, 2),
                "color": CATEGORY_COLORS.get(cat, "#888888"),
            }
            for cat, score in scores
        ]

    def get_recent_views(self, user_id: str) -> list[str]:
        return self.r.lrange(f"user:{user_id}:recent_views", 0, 199)

    def get_recent_events(self, user_id: str, limit: int = 10) -> list[dict]:
        raw = self.r.lrange(f"user:{user_id}:recent_events", 0, limit - 1)
        events = []
        for r in raw:
            try:
                events.append(json.loads(r))
            except (json.JSONDecodeError, TypeError):
                continue
        return events

    def get_item_stats(self, content_id: str) -> dict:
        return self.r.hgetall(f"item:{content_id}:stats") or {}

    def get_item_stats_batch(self, content_ids: list[str]) -> dict[str, dict]:
        pipe = self.r.pipeline()
        for cid in content_ids:
            pipe.hgetall(f"item:{cid}:stats")
        results = pipe.execute()
        return {cid: (res or {}) for cid, res in zip(content_ids, results)}

    def get_recent_affinities(
        self,
        user_id: str,
        limit: int = 50,
        custom_weights: Optional[dict[str, float]] = None,
    ) -> dict[str, float]:
        """Compute category affinities from only the most recent events.

        Reads the recent_events list (already stored by process_event) and
        applies signal weights to build a short-term affinity profile.
        Accepts optional custom_weights to override the default AFFINITY_WEIGHTS.
        """
        weights = custom_weights if custom_weights is not None else AFFINITY_WEIGHTS
        raw = self.r.lrange(f"user:{user_id}:recent_events", 0, limit - 1)
        affinities: dict[str, float] = {cat: 0.0 for cat in CATEGORY_IDS}

        for entry in raw:
            try:
                event = json.loads(entry)
            except (json.JSONDecodeError, TypeError):
                continue
            event_type = event.get("event_type", "")
            category = event.get("category", "")
            if category in affinities and event_type in weights:
                affinities[category] += weights[event_type]

        return affinities

    def get_user_embedding(self, user_id: str) -> Optional[list[float]]:
        raw = self.r.get(f"user:{user_id}:embedding")
        if raw:
            return json.loads(raw)
        return None
