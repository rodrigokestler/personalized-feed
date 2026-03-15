"""
Recommendation orchestrator.

Pipeline: user features -> candidate generation -> ranking -> re-ranking -> feed response.
"""

import json
import logging
import time
from typing import Optional

from sqlalchemy.orm import Session

from app.core.candidate_gen import CandidateGenerator
from app.core.feature_store import FeatureStore, CATEGORY_COLORS
from app.core.ranking_model import RankingService
from app.core.reranker import rerank
from app.db.models import Content, Creator

logger = logging.getLogger(__name__)


class Recommender:
    def __init__(self):
        self.feature_store = FeatureStore()
        self.candidate_gen = CandidateGenerator()
        self.ranking_service = RankingService()
        self._content_cache: dict[str, dict] = {}
        self._creator_cache: dict[str, dict] = {}

    def _load_content_cache(self, db: Session) -> None:
        if self._content_cache:
            return

        items = db.query(Content).all()
        for item in items:
            self._content_cache[item.content_id] = {
                "content_id": item.content_id,
                "creator_id": item.creator_id,
                "category": item.category,
                "title": item.title,
                "duration_sec": item.duration_sec,
                "quality_score": item.quality_score,
                "image_url": item.image_url,
            }

        creators = db.query(Creator).all()
        for c in creators:
            self._creator_cache[c.creator_id] = {
                "id": c.creator_id,
                "name": c.name,
            }

        logger.info(f"Content cache loaded: {len(self._content_cache)} items, {len(self._creator_cache)} creators")

    @staticmethod
    def _normalize_affinities(affinities: dict[str, float]) -> dict[str, float]:
        """Normalize affinity dict values to [0, 1] range."""
        total = sum(abs(v) for v in affinities.values()) or 1.0
        return {k: max(0.0, v / total) for k, v in affinities.items()}

    def _blend_affinities(
        self,
        historical: dict[str, float],
        recent: dict[str, float],
        elasticity: float,
    ) -> dict[str, float]:
        """Blend historical and recent affinities based on elasticity (0-100).

        elasticity=0  → 100% historical (slow adaptation, current behavior)
        elasticity=100 → 100% recent (instant adaptation)
        """
        alpha = elasticity / 100.0

        # If no recent events with signal, fall back to historical
        if not any(v != 0.0 for v in recent.values()):
            return historical

        norm_hist = self._normalize_affinities(historical)
        norm_recent = self._normalize_affinities(recent)

        # Blend: effective = (1-alpha) * historical + alpha * recent
        all_cats = set(norm_hist) | set(norm_recent)
        blended = {}
        for cat in all_cats:
            h = norm_hist.get(cat, 0.0)
            r = norm_recent.get(cat, 0.0)
            blended[cat] = (1 - alpha) * h + alpha * r

        return blended

    def get_feed(
        self,
        user_id: str,
        db: Session,
        page: int = 1,
        size: int = 20,
        elasticity: float = 50.0,
        signal_weights: Optional[dict[str, float]] = None,
    ) -> dict:
        t_start = time.time()

        # Load content into memory if not cached
        self._load_content_cache(db)

        # 1. Get user features from Redis
        user_features = self.feature_store.get_user_features(user_id)
        raw_affinities = user_features["category_affinity"]
        recent_views = user_features["recent_views"]
        avg_watch_pct = user_features["avg_watch_pct"]

        # 2. Compute effective affinities based on elasticity
        if elasticity > 0:
            recent_affinities = self.feature_store.get_recent_affinities(
                user_id, custom_weights=signal_weights
            )
            effective_affinities = self._blend_affinities(
                raw_affinities, recent_affinities, elasticity
            )
        else:
            effective_affinities = raw_affinities

        # 3. Compute user embedding from effective affinities
        user_embedding = user_features.get("embedding")
        if user_embedding is None:
            user_embedding = self.candidate_gen.get_user_embedding_from_affinities(
                effective_affinities
            )

        # 4. Generate candidates (affinity-weighted sampling with FAISS fallback)
        candidate_ids = self.candidate_gen.generate(
            user_embedding, affinities=effective_affinities, n_candidates=200
        )
        n_candidates = len(candidate_ids)

        # 5. Filter already seen
        seen_set = set(recent_views)
        candidate_ids = [cid for cid in candidate_ids if cid not in seen_set]
        n_after_filter = len(candidate_ids)

        # 6. Get item stats for engagement rates
        item_stats = self.feature_store.get_item_stats_batch(candidate_ids)

        # 7. Build feature vectors and score
        features_batch = []
        valid_items = []

        for cid in candidate_ids:
            item_data = self._content_cache.get(cid)
            if item_data is None:
                continue

            stats = item_stats.get(cid, {})
            views = max(int(stats.get("view_count", 1)), 1)
            likes = int(stats.get("like_count", 0))
            eng_rate = likes / views

            feature_vec = self.ranking_service.build_features(
                user_affinities=effective_affinities,
                item_category=item_data["category"],
                item_quality=item_data["quality_score"],
                item_duration=item_data["duration_sec"],
                item_engagement_rate=eng_rate,
                avg_watch_pct=avg_watch_pct,
            )
            features_batch.append(feature_vec)
            valid_items.append(item_data)

        if features_batch:
            ml_scores = self.ranking_service.score(features_batch)
        else:
            ml_scores = []

        # Compute normalized affinity scores from effective affinities
        norm_affinities = self._normalize_affinities(effective_affinities)

        # 8. Attach scores to items — blend ML score with affinity score
        scored_items = []
        for i, item_data in enumerate(valid_items):
            cat = item_data["category"]
            aff_score = norm_affinities.get(cat, 0.0)
            ml_score = ml_scores[i] if i < len(ml_scores) else 0.0
            quality = item_data.get("quality_score", 0.5)

            # Combined score: affinity dominates, ML and quality are secondary signals
            combined = 0.6 * aff_score + 0.25 * ml_score + 0.15 * quality

            scored_items.append(
                {
                    **item_data,
                    "score": combined,
                    "reason": "category_affinity",
                    "category_color": CATEGORY_COLORS.get(item_data["category"], "#888888"),
                    "creator": self._creator_cache.get(
                        item_data["creator_id"], {"id": item_data["creator_id"], "name": "Unknown"}
                    ),
                }
            )

        # Sort by score descending
        scored_items.sort(key=lambda x: x["score"], reverse=True)

        # 9. Re-rank with diversity, exploration, creator fatigue
        offset = (page - 1) * size
        reranked = rerank(scored_items, recent_views, batch_size=offset + size)

        # Paginate
        page_items = reranked[offset : offset + size]

        t_end = time.time()
        latency_ms = (t_end - t_start) * 1000

        # Build response
        feed_items = []
        for item in page_items:
            feed_items.append(
                {
                    "content_id": item["content_id"],
                    "title": item["title"],
                    "category": item["category"],
                    "category_color": item.get("category_color", "#888888"),
                    "creator": item.get("creator", {}),
                    "image_url": item["image_url"],
                    "duration_sec": item["duration_sec"],
                    "score": round(item["score"], 4),
                    "reason": item.get("reason", "category_affinity"),
                }
            )

        return {
            "user_id": user_id,
            "items": feed_items,
            "debug": {
                "candidates_generated": n_candidates,
                "after_filtering": n_after_filter,
                "latency_ms": round(latency_ms, 1),
                "elasticity": elasticity,
            },
        }


# Singleton
_recommender: Optional[Recommender] = None


def get_recommender() -> Recommender:
    global _recommender
    if _recommender is None:
        _recommender = Recommender()
    return _recommender
