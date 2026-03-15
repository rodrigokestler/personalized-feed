"""
Re-ranking layer: applies business rules after the ranking model.

1. Diversity (MMR): prevents category collapse
2. Already-seen filtering
3. Creator fatigue: max 2 items per creator per batch
4. Exploration injection: 15% random items from non-top categories
"""

import random
from collections import Counter


def rerank(
    scored_items: list[dict],
    recent_views: list[str],
    batch_size: int = 20,
    diversity_weight: float = 0.3,
    exploration_pct: float = 0.15,
    max_per_creator: int = 2,
) -> list[dict]:
    # 1. Filter already seen
    seen_set = set(recent_views)
    candidates = [item for item in scored_items if item["content_id"] not in seen_set]

    if not candidates:
        candidates = scored_items  # Fallback if everything was seen

    # 2. Calculate exploration slots
    n_explore = max(1, int(batch_size * exploration_pct))
    n_ranked = batch_size - n_explore

    # 3. MMR selection for ranked slots
    selected = []
    selected_categories: list[str] = []
    creator_counts: Counter = Counter()
    remaining = list(candidates)

    for _ in range(n_ranked):
        if not remaining:
            break

        best_item = None
        best_adjusted_score = -float("inf")

        for item in remaining:
            # Creator fatigue check
            if creator_counts[item["creator_id"]] >= max_per_creator:
                continue

            # Category diversity penalty (MMR)
            cat = item["category"]
            cat_count = selected_categories.count(cat)
            cat_penalty = cat_count / max(len(selected_categories), 1)

            adjusted = (1 - diversity_weight) * item["score"] - diversity_weight * cat_penalty

            if adjusted > best_adjusted_score:
                best_adjusted_score = adjusted
                best_item = item

        if best_item is None:
            # All remaining items hit creator limit, relax constraint
            best_item = max(remaining, key=lambda x: x["score"])

        selected.append(best_item)
        selected_categories.append(best_item["category"])
        creator_counts[best_item["creator_id"]] += 1
        remaining.remove(best_item)

    # 4. Exploration injection (random items from non-dominant categories)
    if remaining and n_explore > 0:
        top_cats = set(c for c, _ in Counter(selected_categories).most_common(3))
        explore_pool = [
            item
            for item in remaining
            if item["category"] not in top_cats
            and item["content_id"] not in seen_set
        ]
        if not explore_pool:
            explore_pool = remaining

        explore_items = random.sample(
            explore_pool, min(n_explore, len(explore_pool))
        )

        # Insert exploration items at random positions
        for item in explore_items:
            item["reason"] = "exploration"
            pos = random.randint(0, len(selected))
            selected.insert(pos, item)

    # 5. Enforce max 40% same category, backfill from remaining
    max_same = int(batch_size * 0.4)
    final = []
    cat_counts: Counter = Counter()
    skipped = []

    for item in selected:
        if cat_counts[item["category"]] < max_same:
            final.append(item)
            cat_counts[item["category"]] += 1
        else:
            skipped.append(item)
        if len(final) >= batch_size:
            break

    # Backfill if we have fewer than batch_size
    if len(final) < batch_size:
        # Pull from remaining candidates not yet selected
        selected_ids = {item["content_id"] for item in final}
        backfill_pool = [
            item for item in candidates
            if item["content_id"] not in selected_ids
            and cat_counts[item["category"]] < max_same
        ]
        backfill_pool.sort(key=lambda x: x["score"], reverse=True)
        for item in backfill_pool:
            if len(final) >= batch_size:
                break
            if cat_counts[item["category"]] < max_same:
                final.append(item)
                cat_counts[item["category"]] += 1

    return final[:batch_size]
