"""
Load and serve the Multi-Task Ranking Model.

Takes candidate items + user features and returns engagement scores.
"""

import logging
from pathlib import Path
from typing import Optional

import numpy as np
import torch
import torch.nn as nn

from app.core.feature_store import CATEGORY_IDS

logger = logging.getLogger(__name__)

MODEL_DIR = Path(__file__).resolve().parent.parent.parent / "models" / "trained"
CAT_TO_IDX = {c: i for i, c in enumerate(CATEGORY_IDS)}

# Score weights: 0.30*P(watch) + 0.25*P(like) + 0.30*P(share) - 0.15*P(skip_proxy)
SCORE_WEIGHTS = {
    "watch": 0.30,
    "like": 0.25,
    "share": 0.30,
}


class MultiTaskRankingModel(nn.Module):
    def __init__(self, input_dim: int = 144):
        super().__init__()
        self.shared = nn.Sequential(
            nn.Linear(input_dim, 256),
            nn.ReLU(),
            nn.BatchNorm1d(256),
            nn.Dropout(0.3),
            nn.Linear(256, 128),
            nn.ReLU(),
            nn.BatchNorm1d(128),
            nn.Dropout(0.3),
        )
        self.like_tower = nn.Sequential(
            nn.Linear(128, 64), nn.ReLU(), nn.Dropout(0.2), nn.Linear(64, 1), nn.Sigmoid()
        )
        self.share_tower = nn.Sequential(
            nn.Linear(128, 64), nn.ReLU(), nn.Dropout(0.2), nn.Linear(64, 1), nn.Sigmoid()
        )
        self.watch_tower = nn.Sequential(
            nn.Linear(128, 64), nn.ReLU(), nn.Dropout(0.2), nn.Linear(64, 1), nn.Sigmoid()
        )

    def forward(self, x: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        shared = self.shared(x)
        p_like = self.like_tower(shared).squeeze(-1)
        p_share = self.share_tower(shared).squeeze(-1)
        p_watch = self.watch_tower(shared).squeeze(-1)
        return p_like, p_share, p_watch


class RankingService:
    def __init__(self):
        self.model: Optional[MultiTaskRankingModel] = None
        self._load()

    def _load(self) -> None:
        path = MODEL_DIR / "ranking_model.pt"
        if not path.exists():
            logger.warning("Ranking model not found. Will use fallback scoring.")
            return

        checkpoint = torch.load(path, map_location="cpu", weights_only=False)
        input_dim = checkpoint.get("input_dim", 144)
        self.model = MultiTaskRankingModel(input_dim=input_dim)
        self.model.load_state_dict(checkpoint["model_state"])
        self.model.eval()
        logger.info("Ranking model loaded.")

    def build_features(
        self,
        user_affinities: dict[str, float],
        item_category: str,
        item_quality: float,
        item_duration: int,
        item_engagement_rate: float,
        avg_watch_pct: float,
    ) -> list[float]:
        """Build 144-dim feature vector for a single (user, item) pair."""
        # User features (64d) — normalize affinities to [0, 1] range
        raw = [user_affinities.get(c, 0.0) for c in CATEGORY_IDS]
        total = sum(abs(v) for v in raw)
        if total > 0:
            user_vec = [max(0.0, v / total) for v in raw]
        else:
            user_vec = [1.0 / len(CATEGORY_IDS)] * len(CATEGORY_IDS)
        user_feat = user_vec + [0.0] * (64 - len(user_vec))

        # Item features (64d)
        cat_onehot = [0.0] * 12
        idx = CAT_TO_IDX.get(item_category, 0)
        cat_onehot[idx] = 1.0
        dur_norm = item_duration / 60.0
        item_feat = cat_onehot + [item_quality, dur_norm, item_engagement_rate] + [0.0] * 49

        # Context features (16d)
        ctx_feat = [avg_watch_pct] + [0.0] * 15

        return user_feat + item_feat + ctx_feat

    def score(self, features_batch: list[list[float]]) -> list[float]:
        """Score a batch of (user, item) feature vectors. Returns combined scores."""
        if self.model is None:
            # Fallback: random scores
            return [np.random.random() for _ in features_batch]

        X = torch.FloatTensor(features_batch)
        with torch.no_grad():
            p_like, p_share, p_watch = self.model(X)

        scores = (
            SCORE_WEIGHTS["watch"] * p_watch.numpy()
            + SCORE_WEIGHTS["like"] * p_like.numpy()
            + SCORE_WEIGHTS["share"] * p_share.numpy()
        )
        return scores.tolist()
