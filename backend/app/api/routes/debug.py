import time

from fastapi import APIRouter, Query

from app.core.feature_store import FeatureStore, CATEGORY_COLORS
from app.core.recommender import Recommender
from app.models.content import AffinityScore, RecentEvent, SessionStats

router = APIRouter()

_fs: FeatureStore | None = None


def get_feature_store() -> FeatureStore:
    global _fs
    if _fs is None:
        _fs = FeatureStore()
    return _fs


@router.get("/debug/user/{user_id}/features")
async def get_user_features(user_id: str):
    fs = get_feature_store()
    features = fs.get_user_features(user_id)
    features["has_embedding"] = features.pop("embedding") is not None
    return {"user_id": user_id, "features": features}


@router.get("/debug/user/{user_id}/affinity")
async def get_user_affinity(
    user_id: str,
    elasticity: float = Query(default=70.0, ge=0.0, le=100.0),
    w_like: float = Query(default=3.0),
    w_share: float = Query(default=5.0),
    w_save: float = Query(default=3.0),
    w_skip: float = Query(default=-0.5),
    w_impression: float = Query(default=0.0),
    w_view: float = Query(default=0.0),
    w_not_interested: float = Query(default=-2.0),
):
    fs = get_feature_store()
    now = time.time()

    # 1. Raw historical affinities (accumulated counters in Redis)
    affinities = fs.get_category_affinities(user_id)
    affinity_scores = [AffinityScore(**a) for a in affinities]

    # 2. Compute effective (blended) affinities — what the feed actually uses
    signal_weights = {
        "like": w_like,
        "share": w_share,
        "save": w_save,
        "skip": w_skip,
        "impression": w_impression,
        "view": w_view,
        "not_interested": w_not_interested,
    }

    raw_affinities = {a.category: a.score for a in affinity_scores}
    recent_affinities = fs.get_recent_affinities(
        user_id, custom_weights=signal_weights
    )

    # Blend using same logic as recommender
    if elasticity > 0 and any(v != 0.0 for v in recent_affinities.values()):
        alpha = elasticity / 100.0
        norm_hist = Recommender._normalize_affinities(raw_affinities)
        norm_recent = Recommender._normalize_affinities(recent_affinities)
        all_cats = set(norm_hist) | set(norm_recent)
        effective = {}
        for cat in all_cats:
            h = norm_hist.get(cat, 0.0)
            r = norm_recent.get(cat, 0.0)
            effective[cat] = (1 - alpha) * h + alpha * r
    else:
        effective = Recommender._normalize_affinities(raw_affinities)

    # Build effective affinities sorted by score desc, scaled to 0-100
    effective_scores = []
    for cat in sorted(effective, key=lambda c: effective[c], reverse=True):
        effective_scores.append({
            "category": cat,
            "score": round(effective[cat] * 100, 1),
            "color": CATEGORY_COLORS.get(cat, "#888888"),
        })

    # 3. Recent events
    raw_events = fs.get_recent_events(user_id, limit=10)
    recent_events = []
    for ev in raw_events:
        ts = ev.get("timestamp", 0)
        ago = now - (ts / 1000) if ts else 0
        recent_events.append(
            RecentEvent(
                event_type=ev.get("event_type", "unknown"),
                content_id=ev.get("content_id", ""),
                category=ev.get("category", "unknown"),
                ago_sec=round(ago, 1),
            )
        )

    # 4. Session stats
    counts = fs.get_user_features(user_id).get("counts_24h", {})
    session_stats = SessionStats(
        items_seen=int(counts.get("views", 0)),
        likes_given=int(counts.get("likes", 0)),
        skips=int(counts.get("skips", 0)),
    )

    return {
        "user_id": user_id,
        "affinities": [s.model_dump() for s in affinity_scores],
        "effective_affinities": effective_scores,
        "recent_events": [e.model_dump() for e in recent_events],
        "session_stats": session_stats.model_dump(),
    }
