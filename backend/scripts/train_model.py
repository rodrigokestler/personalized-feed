"""
Train Two-Tower (candidate generation) and Multi-Task Ranking models.

1. Two-Tower: contrastive learning with positive/negative pairs → user/item embeddings
2. Ranking: multi-task BCE predicting P(like), P(share), P(watch_complete)

Saves to models/trained/two_tower.pt and models/trained/ranking_model.pt
"""

import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from sklearn.model_selection import train_test_split
from sklearn.metrics import roc_auc_score
from torch.utils.data import DataLoader, TensorDataset

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "synthetic"
MODEL_DIR = Path(__file__).resolve().parent.parent / "models" / "trained"

CATEGORY_IDS = [
    "cocina", "tech", "fitness", "humor", "musica", "viajes",
    "gaming", "moda", "ciencia", "deportes", "arte", "finanzas",
]
CAT_TO_IDX = {c: i for i, c in enumerate(CATEGORY_IDS)}


# ─── Models ──────────────────────────────────────────────────────

class TwoTowerModel(nn.Module):
    def __init__(self, n_users: int, n_items: int, embed_dim: int = 128):
        super().__init__()
        self.user_tower = nn.Sequential(
            nn.Embedding(n_users, 256),
            nn.Linear(256, embed_dim),
            nn.ReLU(),
            nn.Linear(embed_dim, embed_dim),
            nn.LayerNorm(embed_dim),
        )
        self.item_tower = nn.Sequential(
            nn.Embedding(n_items, 256),
            nn.Linear(256, embed_dim),
            nn.ReLU(),
            nn.Linear(embed_dim, embed_dim),
            nn.LayerNorm(embed_dim),
        )

    def forward(self, user_ids: torch.Tensor, item_ids: torch.Tensor) -> torch.Tensor:
        user_emb = self.user_tower[0](user_ids)
        for layer in self.user_tower[1:]:
            user_emb = layer(user_emb)

        item_emb = self.item_tower[0](item_ids)
        for layer in self.item_tower[1:]:
            item_emb = layer(item_emb)

        return torch.cosine_similarity(user_emb, item_emb, dim=-1)

    def get_user_embedding(self, user_ids: torch.Tensor) -> torch.Tensor:
        emb = self.user_tower[0](user_ids)
        for layer in self.user_tower[1:]:
            emb = layer(emb)
        return emb

    def get_item_embedding(self, item_ids: torch.Tensor) -> torch.Tensor:
        emb = self.item_tower[0](item_ids)
        for layer in self.item_tower[1:]:
            emb = layer(emb)
        return emb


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


# ─── Data preparation ────────────────────────────────────────────

def load_data() -> tuple[list[dict], list[dict], list[dict]]:
    with open(DATA_DIR / "interactions.json", "r") as f:
        interactions = json.load(f)
    with open(DATA_DIR / "users.json", "r") as f:
        users = json.load(f)
    with open(DATA_DIR / "content.json", "r") as f:
        content = json.load(f)
    return interactions, users, content


def build_id_maps(
    users: list[dict], content: list[dict]
) -> tuple[dict[str, int], dict[str, int]]:
    user_map = {u["user_id"]: i for i, u in enumerate(users)}
    item_map = {c["content_id"]: i for i, c in enumerate(content)}
    return user_map, item_map


def prepare_two_tower_data(
    interactions: list[dict],
    user_map: dict[str, int],
    item_map: dict[str, int],
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Build positive/negative pairs for contrastive learning."""
    users, items, labels = [], [], []

    for inter in interactions:
        uid = user_map.get(inter["user_id"])
        iid = item_map.get(inter["content_id"])
        if uid is None or iid is None:
            continue

        # Positive: liked or watched >80%
        is_positive = inter["did_like"] or inter["watch_pct"] > 0.8
        # Negative: skipped
        is_negative = inter["did_skip"]

        if is_positive:
            users.append(uid)
            items.append(iid)
            labels.append(1.0)
        elif is_negative:
            users.append(uid)
            items.append(iid)
            labels.append(0.0)

    return np.array(users), np.array(items), np.array(labels)


def prepare_ranking_data(
    interactions: list[dict],
    users: list[dict],
    content: list[dict],
    user_map: dict[str, int],
    item_map: dict[str, int],
) -> tuple[np.ndarray, np.ndarray]:
    """Build feature vectors and labels for the ranking model."""
    # Pre-compute user and item aggregate features
    user_prefs = {}
    for u in users:
        prefs = u["preferences"]
        vec = [prefs.get(c, 0.0) for c in CATEGORY_IDS]
        user_prefs[u["user_id"]] = vec

    item_cat = {}
    item_quality = {}
    item_duration = {}
    for c in content:
        item_cat[c["content_id"]] = CAT_TO_IDX.get(c["category"], 0)
        item_quality[c["content_id"]] = c["quality_score"]
        item_duration[c["content_id"]] = c["duration_sec"]

    # Aggregate item engagement rates
    item_likes = defaultdict(int)
    item_views = defaultdict(int)
    for inter in interactions:
        cid = inter["content_id"]
        item_views[cid] += 1
        if inter["did_like"]:
            item_likes[cid] += 1

    features_list = []
    labels_list = []

    for inter in interactions:
        uid = inter["user_id"]
        cid = inter["content_id"]
        if uid not in user_prefs or cid not in item_cat:
            continue

        # User features (64d): 12 category affinities + 52 padding
        user_vec = user_prefs[uid]
        user_feat = user_vec + [0.0] * (64 - len(user_vec))

        # Item features (64d): category one-hot(12) + quality + duration_norm + engagement_rate + 49 padding
        cat_onehot = [0.0] * 12
        cat_onehot[item_cat[cid]] = 1.0
        quality = item_quality.get(cid, 0.5)
        dur_norm = item_duration.get(cid, 20) / 60.0
        views = max(item_views.get(cid, 1), 1)
        eng_rate = item_likes.get(cid, 0) / views
        item_feat = cat_onehot + [quality, dur_norm, eng_rate] + [0.0] * 49

        # Context features (16d): watch_pct + 15 padding
        ctx_feat = [inter["watch_pct"]] + [0.0] * 15

        feature_vec = user_feat + item_feat + ctx_feat  # 144d total

        # Labels
        did_like = 1.0 if inter["did_like"] else 0.0
        did_share = 1.0 if inter["did_share"] else 0.0
        did_watch_complete = 1.0 if inter["watch_pct"] > 0.8 else 0.0

        features_list.append(feature_vec)
        labels_list.append([did_like, did_share, did_watch_complete])

    return np.array(features_list, dtype=np.float32), np.array(labels_list, dtype=np.float32)


# ─── Training ────────────────────────────────────────────────────

def train_two_tower(
    users_arr: np.ndarray,
    items_arr: np.ndarray,
    labels_arr: np.ndarray,
    n_users: int,
    n_items: int,
    epochs: int = 20,
    batch_size: int = 2048,
    lr: float = 1e-3,
) -> TwoTowerModel:
    print("\n═══ Entrenando Two-Tower Model ═══")

    # Split
    idx = np.arange(len(labels_arr))
    train_idx, val_idx = train_test_split(idx, test_size=0.2, random_state=42)

    model = TwoTowerModel(n_users, n_items)
    optimizer = torch.optim.Adam(model.parameters(), lr=lr)
    criterion = nn.BCEWithLogitsLoss()

    for epoch in range(epochs):
        model.train()
        np.random.shuffle(train_idx)
        total_loss = 0
        n_batches = 0

        for i in range(0, len(train_idx), batch_size):
            batch_idx = train_idx[i : i + batch_size]
            u = torch.LongTensor(users_arr[batch_idx])
            it = torch.LongTensor(items_arr[batch_idx])
            y = torch.FloatTensor(labels_arr[batch_idx])

            scores = model(u, it)
            loss = criterion(scores, y)

            optimizer.zero_grad()
            loss.backward()
            optimizer.step()

            total_loss += loss.item()
            n_batches += 1

        # Validation
        model.eval()
        with torch.no_grad():
            u_val = torch.LongTensor(users_arr[val_idx])
            it_val = torch.LongTensor(items_arr[val_idx])
            y_val = labels_arr[val_idx]
            scores_val = model(u_val, it_val).numpy()

            try:
                auc = roc_auc_score(y_val, scores_val)
            except ValueError:
                auc = 0.0

        if (epoch + 1) % 5 == 0 or epoch == 0:
            print(f"  Epoch {epoch + 1}/{epochs} — Loss: {total_loss / n_batches:.4f} — Val AUC: {auc:.4f}")

    print(f"  Final Val AUC: {auc:.4f}")
    return model


def train_ranking(
    features: np.ndarray,
    labels: np.ndarray,
    epochs: int = 30,
    batch_size: int = 2048,
    lr: float = 1e-3,
) -> MultiTaskRankingModel:
    print("\n═══ Entrenando Multi-Task Ranking Model ═══")

    # Split
    X_train, X_val, y_train, y_val = train_test_split(
        features, labels, test_size=0.2, random_state=42
    )

    train_ds = TensorDataset(
        torch.FloatTensor(X_train), torch.FloatTensor(y_train)
    )
    train_dl = DataLoader(train_ds, batch_size=batch_size, shuffle=True)

    model = MultiTaskRankingModel(input_dim=features.shape[1])
    optimizer = torch.optim.Adam(model.parameters(), lr=lr)
    criterion = nn.BCELoss()

    # Task weights
    task_weights = [1.0, 1.5, 2.0]  # like, share, watch_complete

    for epoch in range(epochs):
        model.train()
        total_loss = 0
        n_batches = 0

        for X_batch, y_batch in train_dl:
            p_like, p_share, p_watch = model(X_batch)

            loss = (
                task_weights[0] * criterion(p_like, y_batch[:, 0])
                + task_weights[1] * criterion(p_share, y_batch[:, 1])
                + task_weights[2] * criterion(p_watch, y_batch[:, 2])
            )

            optimizer.zero_grad()
            loss.backward()
            optimizer.step()

            total_loss += loss.item()
            n_batches += 1

        # Validation
        model.eval()
        with torch.no_grad():
            X_v = torch.FloatTensor(X_val)
            y_v = y_val
            p_l, p_s, p_w = model(X_v)
            p_l, p_s, p_w = p_l.numpy(), p_s.numpy(), p_w.numpy()

            aucs = []
            for pred, true, name in [
                (p_l, y_v[:, 0], "like"),
                (p_s, y_v[:, 1], "share"),
                (p_w, y_v[:, 2], "watch"),
            ]:
                try:
                    aucs.append(roc_auc_score(true, pred))
                except ValueError:
                    aucs.append(0.0)

        if (epoch + 1) % 10 == 0 or epoch == 0:
            print(
                f"  Epoch {epoch + 1}/{epochs} — Loss: {total_loss / n_batches:.4f} "
                f"— AUC like: {aucs[0]:.4f}, share: {aucs[1]:.4f}, watch: {aucs[2]:.4f}"
            )

    print(f"  Final AUC — like: {aucs[0]:.4f}, share: {aucs[1]:.4f}, watch: {aucs[2]:.4f}")
    return model


def main() -> None:
    MODEL_DIR.mkdir(parents=True, exist_ok=True)

    print("Cargando datos...")
    interactions, users, content = load_data()
    user_map, item_map = build_id_maps(users, content)
    n_users = len(user_map)
    n_items = len(item_map)
    print(f"  Usuarios: {n_users}, Items: {n_items}, Interacciones: {len(interactions):,}")

    # ─── Two-Tower ───────────────────────────────────────────────
    users_arr, items_arr, labels_arr = prepare_two_tower_data(
        interactions, user_map, item_map
    )
    print(f"  Pares Two-Tower: {len(labels_arr):,} (pos: {int(labels_arr.sum()):,})")

    two_tower = train_two_tower(
        users_arr, items_arr, labels_arr, n_users, n_items
    )
    torch.save(
        {
            "model_state": two_tower.state_dict(),
            "n_users": n_users,
            "n_items": n_items,
            "user_map": user_map,
            "item_map": item_map,
        },
        MODEL_DIR / "two_tower.pt",
    )
    print(f"  Guardado: {MODEL_DIR / 'two_tower.pt'}")

    # ─── Ranking ─────────────────────────────────────────────────
    features, labels = prepare_ranking_data(
        interactions, users, content, user_map, item_map
    )
    print(f"  Features ranking: {features.shape}")

    ranking = train_ranking(features, labels)
    torch.save(
        {"model_state": ranking.state_dict(), "input_dim": features.shape[1]},
        MODEL_DIR / "ranking_model.pt",
    )
    print(f"  Guardado: {MODEL_DIR / 'ranking_model.pt'}")

    print("\nEntrenamiento completado.")


if __name__ == "__main__":
    main()
