"""
Pre-populate Redis with aggregated features from historical interactions.

Runs at backend startup to ensure meaningful recommendations from the first request.
Computes: category affinities, view counters, avg watch pct, item stats.
"""

import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.feature_store import FeatureStore

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "synthetic"


def load_json(filename: str) -> list[dict]:
    path = DATA_DIR / filename
    if not path.exists():
        print(f"WARN: {path} no existe. Ejecuta generate_data.py primero.")
        return []
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def warmup() -> None:
    print("Calentando feature store (Redis)...")

    fs = FeatureStore()

    # Check if already warmed up
    test = fs.get_category_affinities("u_000")
    if test:
        print("Feature store ya tiene datos. Saltando warmup.")
        return

    interactions = load_json("interactions.json")
    if not interactions:
        print("No hay interacciones. Saltando warmup.")
        return

    # ─── Aggregate per-user features ─────────────────────────────
    user_affinities: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    user_watch_pcts: dict[str, list[float]] = defaultdict(list)
    user_counts: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    item_stats: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))

    for inter in interactions:
        uid = inter["user_id"]
        cid = inter["content_id"]
        cat = inter["category"]
        watch_pct = inter["watch_pct"]

        # Category affinity from likes, shares, skips
        if inter["did_like"]:
            user_affinities[uid][cat] += 1.0
            user_counts[uid]["likes"] += 1
            item_stats[cid]["like_count"] += 1

        if inter["did_share"]:
            user_affinities[uid][cat] += 1.5
            user_counts[uid]["shares"] += 1
            item_stats[cid]["share_count"] += 1

        if inter["did_skip"]:
            user_affinities[uid][cat] -= 0.3
            user_counts[uid]["skips"] += 1
            item_stats[cid]["skip_count"] += 1

        # Watch time contributes positively
        if watch_pct > 0.5:
            user_affinities[uid][cat] += watch_pct * 0.5

        user_watch_pcts[uid].append(watch_pct)
        user_counts[uid]["views"] += 1
        item_stats[cid]["view_count"] += 1

    # ─── Write to Redis ──────────────────────────────────────────
    user_ids = sorted(user_affinities.keys())

    for i, uid in enumerate(user_ids):
        # Category affinities
        fs.set_category_affinities(uid, dict(user_affinities[uid]))

        # Avg watch pct
        pcts = user_watch_pcts.get(uid, [])
        if pcts:
            fs.set_avg_watch_pct(uid, float(np.mean(pcts)))

        # 24h counts (use historical totals as starting point)
        counts = user_counts.get(uid, {})
        str_counts = {k: str(v) for k, v in counts.items()}
        fs.set_user_counts(uid, str_counts)

        # User embedding from category affinities (simple normalized vector)
        from app.core.feature_store import CATEGORY_IDS
        affinity_dict = user_affinities[uid]
        # Build 128-dim embedding: 12 affinity values + padding with noise
        aff_vector = [affinity_dict.get(c, 0.0) for c in CATEGORY_IDS]
        # Normalize
        norm = np.linalg.norm(aff_vector)
        if norm > 0:
            aff_vector = [v / norm for v in aff_vector]
        # Pad to 128 dims with small random noise for diversity
        np.random.seed(hash(uid) % 2**31)
        padding = (np.random.randn(128 - len(aff_vector)) * 0.01).tolist()
        embedding = aff_vector + padding
        fs.set_user_embedding(uid, embedding)

        if (i + 1) % 10 == 0:
            print(f"  Usuarios procesados: {i + 1}/{len(user_ids)}")

    # Item stats
    item_count = 0
    for cid, stats in item_stats.items():
        str_stats = {k: str(v) for k, v in stats.items()}
        fs.set_item_stats(cid, str_stats)
        item_count += 1

    print(f"  Items con stats: {item_count}")
    print(f"  Usuarios con features: {len(user_ids)}")
    print("Feature warmup completado.")


if __name__ == "__main__":
    warmup()
