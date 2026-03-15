"""
Candidate Generation using category-weighted sampling + FAISS for diversity.

Primary strategy: weighted sampling by user's category affinities.
Secondary: FAISS nearest-neighbor for serendipity/diversity.
"""

import json
import logging
import random
from pathlib import Path
from typing import Optional

import faiss
import numpy as np

from app.core.feature_store import CATEGORY_IDS

logger = logging.getLogger(__name__)

MODEL_DIR = Path(__file__).resolve().parent.parent.parent / "models" / "trained"
DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "synthetic"


class CandidateGenerator:
    def __init__(self):
        self.index: Optional[faiss.Index] = None
        self.item_ids: list[str] = []
        self.item_embeddings: Optional[np.ndarray] = None
        self.items_by_category: dict[str, list[str]] = {}
        self._load()

    def _load(self) -> None:
        # Load FAISS index
        index_path = MODEL_DIR / "faiss_index.bin"
        ids_path = MODEL_DIR / "item_ids.json"
        emb_path = MODEL_DIR / "item_embeddings.npy"

        if index_path.exists():
            self.index = faiss.read_index(str(index_path))
            with open(ids_path, "r") as f:
                self.item_ids = json.load(f)
            if emb_path.exists():
                self.item_embeddings = np.load(emb_path)
            logger.info(f"FAISS index loaded: {self.index.ntotal} items")

        # Load content catalog indexed by category
        content_path = DATA_DIR / "content.json"
        if content_path.exists():
            with open(content_path, "r") as f:
                content = json.load(f)
            for item in content:
                cat = item["category"]
                self.items_by_category.setdefault(cat, []).append(item["content_id"])
            logger.info(f"Content catalog loaded: {sum(len(v) for v in self.items_by_category.values())} items in {len(self.items_by_category)} categories")

    def generate(
        self,
        user_embedding: list[float],
        affinities: dict[str, float] | None = None,
        n_candidates: int = 200,
    ) -> list[str]:
        """Generate candidates using affinity-weighted category sampling."""
        if not affinities or not self.items_by_category:
            # Fallback to FAISS or random
            return self._generate_faiss(user_embedding, n_candidates)

        # Normalize affinities to positive weights for sampling
        # Shift so minimum is slightly positive
        min_val = min(affinities.values()) if affinities else 0
        shifted = {k: v - min_val + 0.1 for k, v in affinities.items()}
        total = sum(shifted.values())
        weights = {k: v / total for k, v in shifted.items()}

        # Sample candidates proportionally to affinity
        candidates = set()
        all_categories = list(self.items_by_category.keys())

        for _ in range(n_candidates * 2):  # Oversample to handle dedup
            if len(candidates) >= n_candidates:
                break

            # Pick category by weight
            r = random.random()
            cumulative = 0
            chosen_cat = all_categories[0]
            for cat in all_categories:
                cumulative += weights.get(cat, 0.01)
                if r <= cumulative:
                    chosen_cat = cat
                    break

            # Pick random item from that category
            cat_items = self.items_by_category.get(chosen_cat, [])
            if cat_items:
                item = random.choice(cat_items)
                candidates.add(item)

        return list(candidates)[:n_candidates]

    def _generate_faiss(
        self, user_embedding: list[float], n_candidates: int
    ) -> list[str]:
        if self.index is None:
            return random.sample(self.item_ids, min(n_candidates, len(self.item_ids)))

        query = np.array([user_embedding], dtype=np.float32)
        faiss.normalize_L2(query)
        _, indices = self.index.search(query, n_candidates)

        return [
            self.item_ids[idx]
            for idx in indices[0]
            if 0 <= idx < len(self.item_ids)
        ]

    def get_user_embedding_from_affinities(
        self, affinities: dict[str, float]
    ) -> list[float]:
        """Compute a 128-dim user embedding from category affinity scores."""
        aff_vector = [affinities.get(c, 0.0) for c in CATEGORY_IDS]
        norm = np.linalg.norm(aff_vector)
        if norm > 0:
            aff_vector = [v / norm for v in aff_vector]
        padding = [0.0] * (128 - len(aff_vector))
        return aff_vector + padding
