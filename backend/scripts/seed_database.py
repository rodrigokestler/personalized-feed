"""
Poblar PostgreSQL con datos sintéticos generados por generate_data.py.

Idempotente: si los datos ya existen, no los duplica.
Se ejecuta al arrancar el backend (docker-compose command).
"""

import json
import sys
from pathlib import Path

# Add parent to path for imports
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import settings
from app.db.database import Base, engine, SessionLocal
from app.db.models import User, Creator, Content, Interaction

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "synthetic"


def load_json(filename: str) -> list[dict]:
    path = DATA_DIR / filename
    if not path.exists():
        print(f"WARN: {path} no existe. Ejecuta generate_data.py primero.")
        return []
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def seed() -> None:
    print("Creando tablas...")
    Base.metadata.create_all(bind=engine)

    db = SessionLocal()
    try:
        # Check if already seeded
        existing = db.query(Content).first()
        if existing:
            print("Base de datos ya tiene datos. Saltando seed.")
            return

        # Creators
        creators = load_json("creators.json")
        if creators:
            db.bulk_insert_mappings(Creator, creators)
            print(f"  Creadores: {len(creators)}")

        # Users
        users = load_json("users.json")
        if users:
            user_rows = [
                {
                    "user_id": u["user_id"],
                    "username": u["username"],
                    "archetype": u["archetype"],
                    "preferences": json.dumps(u["preferences"]),
                }
                for u in users
            ]
            db.bulk_insert_mappings(User, user_rows)
            print(f"  Usuarios: {len(user_rows)}")

        # Content
        content = load_json("content.json")
        if content:
            content_rows = [
                {
                    "content_id": c["content_id"],
                    "creator_id": c["creator_id"],
                    "category": c["category"],
                    "title": c["title"],
                    "description": c["description"],
                    "hashtags": json.dumps(c["hashtags"]),
                    "duration_sec": c["duration_sec"],
                    "language": c["language"],
                    "quality_score": c["quality_score"],
                    "image_url": c["image_url"],
                }
                for c in content
            ]
            db.bulk_insert_mappings(Content, content_rows)
            print(f"  Contenido: {len(content_rows)}")

        # Interactions (in batches to avoid memory issues)
        interactions = load_json("interactions.json")
        if interactions:
            batch_size = 10000
            for i in range(0, len(interactions), batch_size):
                batch = interactions[i : i + batch_size]
                rows = [
                    {
                        "user_id": inter["user_id"],
                        "content_id": inter["content_id"],
                        "category": inter["category"],
                        "event_type": "historical",
                        "watch_pct": inter["watch_pct"],
                        "watch_duration_ms": inter["watch_duration_ms"],
                        "did_like": inter["did_like"],
                        "did_share": inter["did_share"],
                        "did_skip": inter["did_skip"],
                    }
                    for inter in batch
                ]
                db.bulk_insert_mappings(Interaction, rows)
                db.flush()
                if (i + batch_size) % 50000 == 0:
                    print(
                        f"    Interacciones: {min(i + batch_size, len(interactions)):,}/{len(interactions):,}"
                    )
            print(f"  Interacciones: {len(interactions):,}")

        db.commit()
        print("\nSeed completado exitosamente.")

    except Exception as e:
        db.rollback()
        print(f"Error durante seed: {e}")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed()
