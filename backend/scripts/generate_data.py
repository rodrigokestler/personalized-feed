"""
Generador de datos sintéticos para el POC de recomendación.

Genera:
1. 12 categorías
2. 200 creadores
3. 5,000 items de contenido con títulos de templates
4. 5,000 imágenes placeholder (400x500)
5. 50 usuarios (10 por arquetipo)
6. 500,000 interacciones históricas con sesgos por arquetipo

Uso: python scripts/generate_data.py [--force]
"""

import argparse
import json
import os
import random
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
from faker import Faker
from PIL import Image, ImageDraw, ImageFont

fake = Faker("es_ES")
random.seed(42)
np.random.seed(42)

# ─── Paths ───────────────────────────────────────────────────────
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
SYNTHETIC_DIR = DATA_DIR / "synthetic"
IMAGES_DIR = DATA_DIR / "images"

# ─── Categorías ──────────────────────────────────────────────────
CATEGORIES = [
    {"id": "cocina", "name": "Cocina y Recetas", "color": "#FF6B35"},
    {"id": "tech", "name": "Tecnología", "color": "#4ECDC4"},
    {"id": "fitness", "name": "Fitness y Ejercicio", "color": "#45B7D1"},
    {"id": "humor", "name": "Humor y Memes", "color": "#FFA07A"},
    {"id": "musica", "name": "Música", "color": "#DDA0DD"},
    {"id": "viajes", "name": "Viajes", "color": "#98D8C8"},
    {"id": "gaming", "name": "Gaming", "color": "#7B68EE"},
    {"id": "moda", "name": "Moda y Estilo", "color": "#FFB6C1"},
    {"id": "ciencia", "name": "Ciencia", "color": "#87CEEB"},
    {"id": "deportes", "name": "Deportes", "color": "#90EE90"},
    {"id": "arte", "name": "Arte y Diseño", "color": "#DEB887"},
    {"id": "finanzas", "name": "Finanzas Personales", "color": "#FFD700"},
]

CATEGORY_MAP = {c["id"]: c for c in CATEGORIES}
CATEGORY_IDS = [c["id"] for c in CATEGORIES]

CATEGORY_EMOJIS = {
    "cocina": "cooking",
    "tech": "tech",
    "fitness": "fitness",
    "humor": "humor",
    "musica": "music",
    "viajes": "travel",
    "gaming": "gaming",
    "moda": "fashion",
    "ciencia": "science",
    "deportes": "sports",
    "arte": "art",
    "finanzas": "finance",
}

# ─── Templates de títulos ────────────────────────────────────────
TITLE_TEMPLATES = {
    "cocina": [
        "Pasta carbonara en {n} minutos",
        "Receta secreta de tacos al pastor",
        "Cómo hacer sushi como un chef",
        "Galletas fáciles para principiantes",
        "El mejor guacamole que vas a probar",
        "{n} recetas con pollo",
        "Desayuno saludable en {n} minutos",
        "Cena rápida para dos",
        "Postre de chocolate sin horno",
        "Smoothie energético matutino",
    ],
    "tech": [
        "iPhone review completo",
        "{n} trucos de VS Code que no conocías",
        "Por qué me cambié a Linux",
        "Python vs JavaScript: cuál es mejor",
        "Automatiza tu flujo de trabajo con AI",
        "Setup tour 2024",
        "Las mejores apps de productividad",
        "Raspberry Pi: {n} proyectos increíbles",
        "Nuevo MacBook Pro: ¿vale la pena?",
        "Programación en {n} minutos al día",
    ],
    "fitness": [
        "Rutina de pecho en {n} minutos",
        "{n} ejercicios para abdominales",
        "Transformación {n} semanas",
        "Error #1 que cometes en sentadillas",
        "Rutina full body sin equipo",
        "Cómo mejorar tu resistencia",
        "Yoga para principiantes",
        "Cardio HIIT de {n} minutos",
        "Estiramientos post-entreno",
        "Plan de alimentación fitness",
    ],
    "humor": [
        "Expectativa vs Realidad",
        "Cuando tu mamá te llama por tu nombre completo",
        "Cosas que pasan en el trabajo",
        "Si los animales hablaran",
        "Tipos de compañeros de clase",
        "Humor de oficina compilación",
        "Fails de la semana #{n}",
        "Memes que curan el alma",
        "Bromas telefónicas nivel experto",
        "Situaciones incómodas cotidianas",
    ],
    "musica": [
        "Cover acústico: éxitos del momento",
        "Cómo aprender guitarra en {n} días",
        "Top {n} canciones del mes",
        "Producción musical desde cero",
        "Beat making en vivo",
        "Las mejores voces del underground",
        "Tutorial de piano para principiantes",
        "Playlist para estudiar",
        "Historia de la música latina",
        "Freestyle session #{n}",
    ],
    "viajes": [
        "Guía completa: Ciudad de México",
        "Top {n} playas de Latinoamérica",
        "Viajando con mochila por Europa",
        "Comida callejera en Bangkok",
        "{n} lugares que debes visitar antes de morir",
        "Tips para viajeros solitarios",
        "Presupuesto: vacaciones por menos de $500",
        "Ruta por la Patagonia",
        "Los mejores hostels del mundo",
        "Guía de Japón en {n} minutos",
    ],
    "gaming": [
        "Fortnite: guía para principiantes",
        "Top {n} mejores RPGs de 2024",
        "Minecraft gameplay sin comentarios",
        "Cómo subir de rango en Valorant",
        "Review: ¿vale la pena Elden Ring?",
        "Build OP para Genshin Impact",
        "Speedrun en {n} minutos",
        "Los juegos más esperados del año",
        "Comparativa de consolas 2024",
        "Easter eggs que no conocías",
    ],
    "moda": [
        "Outfits casuales para la semana",
        "Tendencias primavera-verano 2024",
        "Cómo combinar colores",
        "Haul de ropa económica",
        "Accesorios que transforman tu look",
        "{n} looks con una sola prenda",
        "Moda sostenible: guía práctica",
        "Los básicos que necesitas en tu closet",
        "Street style compilation",
        "DIY: customiza tu ropa",
    ],
    "ciencia": [
        "Qué hay dentro de un agujero negro",
        "{n} datos científicos que te volarán la mente",
        "El futuro de la inteligencia artificial",
        "Cómo funciona realmente el ADN",
        "Experimento casero: volcán químico",
        "La verdad sobre el cambio climático",
        "Física cuántica explicada fácil",
        "Descubrimientos científicos de 2024",
        "Vida en otros planetas: la evidencia",
        "Neurociencia del aprendizaje",
    ],
    "deportes": [
        "Mejores goles de la temporada",
        "Entrenamiento de velocidad para fútbol",
        "NBA: jugadas de la semana",
        "Análisis táctico: Champions League",
        "Los atletas más rápidos del mundo",
        "Tennis: cómo mejorar tu saque",
        "Boxeo para principiantes",
        "Resumen de la jornada #{n}",
        "Natación: técnica de crol perfecta",
        "Las mejores carreras de F1",
    ],
    "arte": [
        "Pintura al óleo para principiantes",
        "Cómo dibujar retratos realistas",
        "Arte digital: tutorial de Procreate",
        "{n} técnicas de acuarela",
        "Visita al museo: obras imperdibles",
        "Lettering creativo paso a paso",
        "Escultura en arcilla desde cero",
        "Fotografía de paisajes: tips pro",
        "Historia del arte en {n} minutos",
        "Ilustración digital: de boceto a final",
    ],
    "finanzas": [
        "Cómo ahorrar tu primer millón",
        "Inversiones para principiantes",
        "{n} hábitos de millonarios",
        "Cripto: lo que necesitas saber en 2024",
        "Presupuesto personal paso a paso",
        "Errores financieros comunes",
        "Cómo salir de deudas en {n} meses",
        "Fondos indexados explicados",
        "Ingresos pasivos: guía completa",
        "La regla del 50/30/20",
    ],
}

# ─── Arquetipos de usuario ───────────────────────────────────────
USER_ARCHETYPES = [
    {
        "name": "Foodie Tech",
        "preferences": {
            "cocina": 0.40,
            "tech": 0.35,
            "ciencia": 0.15,
            "otros": 0.10,
        },
        "behavior": {
            "avg_session_min": 15,
            "like_rate": 0.12,
            "share_rate": 0.03,
        },
    },
    {
        "name": "Fitness Bro",
        "preferences": {
            "fitness": 0.45,
            "deportes": 0.25,
            "cocina": 0.15,
            "otros": 0.15,
        },
        "behavior": {
            "avg_session_min": 8,
            "like_rate": 0.08,
            "share_rate": 0.05,
        },
    },
    {
        "name": "Creative Soul",
        "preferences": {
            "arte": 0.35,
            "musica": 0.30,
            "moda": 0.20,
            "otros": 0.15,
        },
        "behavior": {
            "avg_session_min": 20,
            "like_rate": 0.15,
            "share_rate": 0.04,
        },
    },
    {
        "name": "Gamer",
        "preferences": {
            "gaming": 0.50,
            "tech": 0.25,
            "humor": 0.15,
            "otros": 0.10,
        },
        "behavior": {
            "avg_session_min": 25,
            "like_rate": 0.10,
            "share_rate": 0.02,
        },
    },
    {
        "name": "Explorer",
        "preferences": {
            "viajes": 0.35,
            "cocina": 0.20,
            "arte": 0.20,
            "ciencia": 0.15,
            "otros": 0.10,
        },
        "behavior": {
            "avg_session_min": 12,
            "like_rate": 0.11,
            "share_rate": 0.06,
        },
    },
]


def hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    hex_color = hex_color.lstrip("#")
    return tuple(int(hex_color[i : i + 2], 16) for i in (0, 2, 4))


def darken(rgb: tuple[int, int, int], factor: float = 0.7) -> tuple[int, int, int]:
    return tuple(int(c * factor) for c in rgb)


# ─── Generators ──────────────────────────────────────────────────

def generate_categories() -> list[dict]:
    print(f"  Categorías: {len(CATEGORIES)}")
    return CATEGORIES


def generate_creators(n: int = 200) -> list[dict]:
    creators = []
    for i in range(n):
        creators.append(
            {
                "creator_id": f"creator_{i:03d}",
                "name": fake.name(),
                "bio": fake.sentence(nb_words=10),
                "follower_count": random.randint(100, 500000),
            }
        )
    print(f"  Creadores: {len(creators)}")
    return creators


def generate_content(creators: list[dict], n: int = 5000) -> list[dict]:
    items = []
    for i in range(n):
        category = random.choice(CATEGORY_IDS)
        templates = TITLE_TEMPLATES[category]
        title = random.choice(templates).format(n=random.randint(3, 30))
        creator = random.choice(creators)

        duration = max(5, min(60, int(np.random.normal(20, 8))))

        items.append(
            {
                "content_id": f"c_{i:05d}",
                "creator_id": creator["creator_id"],
                "category": category,
                "title": title,
                "description": fake.sentence(nb_words=12),
                "hashtags": [
                    f"#{category}",
                    f"#{fake.word()}",
                    f"#{fake.word()}",
                ],
                "duration_sec": duration,
                "language": "es",
                "quality_score": round(random.uniform(0.3, 1.0), 2),
                "upload_timestamp": fake.date_time_between(
                    start_date="-90d", end_date="now", tzinfo=timezone.utc
                ).isoformat(),
                "image_url": f"/static/images/c_{i:05d}.jpg",
            }
        )
    print(f"  Contenido: {len(items)}")
    return items


def generate_placeholder_image(
    content_id: str,
    title: str,
    category: str,
    category_color: str,
    output_path: Path,
) -> None:
    rgb = hex_to_rgb(category_color)
    dark_rgb = darken(rgb, 0.6)

    img = Image.new("RGB", (400, 500), color=rgb)
    draw = ImageDraw.Draw(img)

    # Gradient effect (top to bottom darkening)
    for y in range(500):
        factor = 1.0 - (y / 500) * 0.4
        row_color = tuple(int(c * factor) for c in rgb)
        draw.line([(0, y), (399, y)], fill=row_color)

    # Category label centered
    label = CATEGORY_EMOJIS.get(category, category).upper()
    try:
        font_large = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 36)
        font_small = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 16)
        font_tiny = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 12)
    except OSError:
        font_large = ImageFont.load_default()
        font_small = ImageFont.load_default()
        font_tiny = ImageFont.load_default()

    # Category label
    bbox = draw.textbbox((0, 0), label, font=font_large)
    tw = bbox[2] - bbox[0]
    draw.text(((400 - tw) / 2, 180), label, fill="white", font=font_large)

    # Title (truncated)
    short_title = title[:38] + "..." if len(title) > 38 else title
    draw.text((20, 350), short_title, fill="white", font=font_small)

    # Content ID for debugging
    draw.text((20, 460), content_id, fill=(255, 255, 255, 180), font=font_tiny)

    # Category bar at bottom
    draw.rectangle([(0, 480), (400, 500)], fill=dark_rgb)
    draw.text((10, 482), category.upper(), fill="white", font=font_tiny)

    img.save(output_path, "JPEG", quality=85)


def generate_images(content_items: list[dict]) -> None:
    IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    total = len(content_items)
    for i, item in enumerate(content_items):
        output_path = IMAGES_DIR / f"{item['content_id']}.jpg"
        if output_path.exists():
            continue
        cat_color = CATEGORY_MAP[item["category"]]["color"]
        generate_placeholder_image(
            item["content_id"],
            item["title"],
            item["category"],
            cat_color,
            output_path,
        )
        if (i + 1) % 500 == 0:
            print(f"    Imágenes: {i + 1}/{total}")
    print(f"  Imágenes: {total}")


def generate_users(n_per_archetype: int = 10) -> list[dict]:
    users = []
    user_idx = 0
    for archetype in USER_ARCHETYPES:
        for j in range(n_per_archetype):
            # Add random variation to preferences
            prefs = {}
            for cat, weight in archetype["preferences"].items():
                if cat == "otros":
                    continue
                variation = np.random.normal(0, 0.05)
                prefs[cat] = max(0.01, weight + variation)

            # Distribute "otros" across remaining categories
            assigned = set(prefs.keys())
            otros_weight = archetype["preferences"].get("otros", 0.10)
            remaining = [c for c in CATEGORY_IDS if c not in assigned]
            for cat in remaining:
                prefs[cat] = otros_weight / len(remaining) + np.random.normal(
                    0, 0.01
                )
                prefs[cat] = max(0.01, prefs[cat])

            # Normalize
            total = sum(prefs.values())
            prefs = {k: round(v / total, 3) for k, v in prefs.items()}

            users.append(
                {
                    "user_id": f"u_{user_idx:03d}",
                    "username": fake.user_name(),
                    "archetype": archetype["name"],
                    "preferences": prefs,
                    "behavior": archetype["behavior"],
                }
            )
            user_idx += 1
    print(f"  Usuarios: {len(users)}")
    return users


def weighted_random_choice(preferences: dict[str, float]) -> str:
    categories = list(preferences.keys())
    weights = list(preferences.values())
    return random.choices(categories, weights=weights, k=1)[0]


def random_item_from_category(
    items_by_category: dict[str, list[dict]], category: str
) -> dict:
    if category in items_by_category and items_by_category[category]:
        return random.choice(items_by_category[category])
    # Fallback to random category
    cat = random.choice(list(items_by_category.keys()))
    return random.choice(items_by_category[cat])


def random_timestamp_last_30_days() -> str:
    now = datetime.now(timezone.utc)
    delta = timedelta(seconds=random.randint(0, 30 * 24 * 3600))
    return (now - delta).isoformat()


def generate_interactions(
    users: list[dict],
    content_items: list[dict],
    n_per_user: int = 10000,
) -> list[dict]:
    # Index items by category
    items_by_category: dict[str, list[dict]] = {}
    for item in content_items:
        items_by_category.setdefault(item["category"], []).append(item)

    interactions = []
    for u_idx, user in enumerate(users):
        prefs = user["preferences"]
        behavior = user["behavior"]

        for _ in range(n_per_user):
            category = weighted_random_choice(prefs)
            item = random_item_from_category(items_by_category, category)
            affinity = prefs.get(item["category"], 0.05)

            watch_pct = float(
                np.clip(np.random.beta(affinity * 10, (1 - affinity) * 5), 0, 1)
            )

            did_like = (
                watch_pct > 0.7
                and random.random() < behavior["like_rate"] * (1 + affinity)
            )
            did_share = (
                watch_pct > 0.8
                and random.random() < behavior["share_rate"] * (1 + affinity)
            )
            did_skip = watch_pct < 0.15

            interactions.append(
                {
                    "user_id": user["user_id"],
                    "content_id": item["content_id"],
                    "category": item["category"],
                    "watch_pct": round(watch_pct, 3),
                    "watch_duration_ms": int(
                        watch_pct * item["duration_sec"] * 1000
                    ),
                    "did_like": did_like,
                    "did_share": did_share,
                    "did_skip": did_skip,
                    "timestamp": random_timestamp_last_30_days(),
                }
            )
        if (u_idx + 1) % 10 == 0:
            print(f"    Interacciones: usuario {u_idx + 1}/{len(users)}")

    print(f"  Interacciones: {len(interactions)}")
    return interactions


def print_stats(users: list[dict], interactions: list[dict]) -> None:
    print("\n─── Estadísticas ───")
    # Group interactions by archetype and category
    user_archetype = {u["user_id"]: u["archetype"] for u in users}
    arch_cat_counts: dict[str, dict[str, int]] = {}

    for inter in interactions:
        arch = user_archetype[inter["user_id"]]
        cat = inter["category"]
        arch_cat_counts.setdefault(arch, {}).setdefault(cat, 0)
        arch_cat_counts[arch][cat] += 1

    for arch, cats in sorted(arch_cat_counts.items()):
        total = sum(cats.values())
        print(f"\n  {arch}:")
        for cat, count in sorted(cats.items(), key=lambda x: -x[1])[:5]:
            pct = count / total * 100
            print(f"    {cat:12s}: {pct:5.1f}% ({count:,})")


def save_json(data: object, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, default=str)


def main() -> None:
    parser = argparse.ArgumentParser(description="Genera datos sintéticos")
    parser.add_argument("--force", action="store_true", help="Regenerar todo")
    args = parser.parse_args()

    files_exist = all(
        (SYNTHETIC_DIR / f).exists()
        for f in [
            "categories.json",
            "creators.json",
            "content.json",
            "users.json",
            "interactions.json",
        ]
    )

    if files_exist and not args.force:
        print("Datos ya existen. Usa --force para regenerar.")
        return

    print("Generando datos sintéticos...\n")

    categories = generate_categories()
    save_json(categories, SYNTHETIC_DIR / "categories.json")

    creators = generate_creators(200)
    save_json(creators, SYNTHETIC_DIR / "creators.json")

    content = generate_content(creators, 5000)
    save_json(content, SYNTHETIC_DIR / "content.json")

    print("  Generando imágenes placeholder...")
    generate_images(content)

    users = generate_users(10)
    save_json(users, SYNTHETIC_DIR / "users.json")

    print("  Generando interacciones (esto puede tardar ~30s)...")
    interactions = generate_interactions(users, content, 10000)
    save_json(interactions, SYNTHETIC_DIR / "interactions.json")

    print_stats(users, interactions)
    print("\nDatos generados exitosamente.")


if __name__ == "__main__":
    main()
