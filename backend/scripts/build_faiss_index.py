"""
Build FAISS index from item embeddings extracted from the trained Two-Tower model.

Produces: models/trained/faiss_index.bin and models/trained/item_ids.json
"""

import json
import sys
from pathlib import Path

import faiss
import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

MODEL_DIR = Path(__file__).resolve().parent.parent / "models" / "trained"


def main() -> None:
    print("Construyendo índice FAISS...")

    checkpoint_path = MODEL_DIR / "two_tower.pt"
    if not checkpoint_path.exists():
        print("ERROR: two_tower.pt no encontrado. Ejecuta train_model.py primero.")
        return

    checkpoint = torch.load(checkpoint_path, map_location="cpu", weights_only=False)

    n_users = checkpoint["n_users"]
    n_items = checkpoint["n_items"]
    item_map = checkpoint["item_map"]

    # Reconstruct model
    from scripts.train_model import TwoTowerModel

    model = TwoTowerModel(n_users, n_items)
    model.load_state_dict(checkpoint["model_state"])
    model.eval()

    # Extract all item embeddings
    print(f"  Extrayendo embeddings de {n_items} items...")
    item_ids_sorted = sorted(item_map.keys(), key=lambda k: item_map[k])
    item_indices = torch.arange(n_items)

    with torch.no_grad():
        item_embeddings = model.get_item_embedding(item_indices).numpy()

    # Normalize for inner product search
    faiss.normalize_L2(item_embeddings)

    # Build IndexFlatIP (exact inner product search — fine for 5K items)
    embed_dim = item_embeddings.shape[1]
    index = faiss.IndexFlatIP(embed_dim)
    index.add(item_embeddings)

    print(f"  Índice FAISS: {index.ntotal} vectores, {embed_dim}d")

    # Save
    faiss.write_index(index, str(MODEL_DIR / "faiss_index.bin"))
    with open(MODEL_DIR / "item_ids.json", "w") as f:
        json.dump(item_ids_sorted, f)

    # Also save raw item embeddings for the recommender
    np.save(MODEL_DIR / "item_embeddings.npy", item_embeddings)

    print(f"  Guardado: faiss_index.bin, item_ids.json, item_embeddings.npy")
    print("Índice FAISS construido exitosamente.")


if __name__ == "__main__":
    main()
