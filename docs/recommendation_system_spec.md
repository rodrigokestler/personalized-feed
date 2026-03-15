# Sistema de Recomendación de Contenido — Especificación para POC

## Resumen del Proyecto

Construir un Proof of Concept de un sistema de recomendación de contenido estilo Instagram/TikTok. El sistema debe capturar interacciones del usuario en un feed, procesarlas en un feature store, y alimentar un modelo de ranking multi-task que personalice el feed en tiempo real. El usuario debe poder scrollear un feed visual con contenido variado y observar cómo el algoritmo se adapta a sus interacciones.

---

## Infraestructura y Setup

### Estructura del proyecto

```
personalized-feed/
├── docker-compose.yml              # Orquesta todos los servicios
├── CLAUDE.md                       # Instrucciones para Claude Code
├── .gitignore
│
├── backend/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py                 # FastAPI app principal
│   │   ├── config.py               # Settings con pydantic-settings
│   │   ├── api/
│   │   │   ├── routes/
│   │   │   │   ├── feed.py         # GET /feed/{user_id} + GET /users + GET /content/{id}
│   │   │   │   ├── events.py       # POST /events/batch → recibir interacciones
│   │   │   │   ├── health.py       # GET /health
│   │   │   │   └── debug.py        # GET /debug/user/{user_id}/features + /affinity (raw + effective)
│   │   │   └── deps.py             # Dependencias compartidas (get_db, get_redis)
│   │   ├── core/
│   │   │   ├── feature_store.py    # Feature store online (Redis) + get_recent_affinities()
│   │   │   ├── candidate_gen.py    # Affinity-weighted sampling + FAISS fallback
│   │   │   ├── ranking_model.py    # Modelo multi-task PyTorch (144d → 3 towers)
│   │   │   ├── reranker.py         # MMR diversidad + exploración + creator fatigue
│   │   │   └── recommender.py      # Orquestador con elasticity blending
│   │   ├── models/
│   │   │   ├── events.py           # Pydantic models para eventos
│   │   │   └── content.py          # Pydantic models para contenido
│   │   ├── workers/
│   │   │   └── event_consumer.py   # Kafka consumer que actualiza features en tiempo real
│   │   └── db/
│   │       ├── database.py         # Conexión PostgreSQL con SQLAlchemy
│   │       └── models.py           # ORM models (users, content, interactions)
│   │
│   └── scripts/
│       ├── generate_data.py        # Generador de datos sintéticos
│       ├── seed_database.py        # Poblar PostgreSQL con contenido
│       ├── train_model.py          # Entrenar modelo de ranking
│       ├── build_faiss_index.py    # Construir índice FAISS
│       └── warmup_features.py      # Pre-popular features en Redis
│
├── frontend/
│   ├── Dockerfile
│   ├── package.json
│   ├── vite.config.js
│   ├── postcss.config.js
│   ├── tailwind.config.js
│   ├── index.html
│   └── src/
│       ├── main.jsx
│       ├── App.jsx                 # Root: estado de elasticity, batchSize, signalWeights
│       ├── api/
│       │   └── client.js           # Axios instance configurado
│       ├── components/
│       │   ├── Feed.jsx            # Feed single-column infinito con config params
│       │   ├── ContentCard.jsx     # Card 16:9 con imagen + metadata + badge exploración
│       │   ├── DebugPanel.jsx      # Panel con config sliders + effective/raw affinities toggle
│       │   ├── UserSelector.jsx    # Selector de usuario agrupado por arquetipo
│       │   └── InteractionBar.jsx  # Botones de like, share, save, not_interested
│       ├── hooks/
│       │   ├── useFeedTracker.js   # Hook con IntersectionObserver + buffer
│       │   └── useInfiniteScroll.js # Hook para cargar más contenido al scrollear
│       └── styles/
│           └── index.css           # Tailwind CSS
│
├── docs/
│   ├── recommendation_system_spec.md    # Este documento
│   ├── recommendation_system_tdd.docx   # Technical Design Document
│   ├── recommendation_system_tdd.pdf    # TDD en PDF
│   └── personalization-diagram.html     # Diagrama interactivo del pipeline (6 tabs)
│
├── data/                           # Generado por scripts, en .gitignore
│   ├── images/                     # Imágenes placeholder (generadas con Pillow)
│   └── synthetic/                  # JSONs de datos generados
│       ├── users.json
│       ├── content.json
│       ├── interactions.json
│       └── categories.json
│
└── models/
    └── trained/                    # Modelos entrenados + índice FAISS
        ├── ranking_model.pt        # Modelo multi-task (generado por train_model.py)
        ├── faiss_index.bin         # Índice FAISS (generado por build_faiss_index.py)
        ├── item_embeddings.npy     # Embeddings de items (generado por build_faiss_index.py)
        └── item_ids.json           # Mapeo de IDs (generado por build_faiss_index.py)
```

### docker-compose.yml

```yaml
version: "3.9"

services:

  # ─── Base de datos ───────────────────────────────────────────
  postgres:
    image: postgres:16-alpine
    environment:
      POSTGRES_DB: recommendations
      POSTGRES_USER: recsys
      POSTGRES_PASSWORD: recsys_dev
    ports:
      - "5432:5432"
    volumes:
      - postgres_data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U recsys -d recommendations"]
      interval: 5s
      timeout: 5s
      retries: 5

  # ─── Feature Store (cache de features en tiempo real) ────────
  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"
    command: redis-server --maxmemory 256mb --maxmemory-policy allkeys-lru
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 5s
      timeout: 5s
      retries: 5

  # ─── Message Broker ──────────────────────────────────────────
  zookeeper:
    image: confluentinc/cp-zookeeper:7.5.0
    environment:
      ZOOKEEPER_CLIENT_PORT: 2181
      ZOOKEEPER_TICK_TIME: 2000

  kafka:
    image: confluentinc/cp-kafka:7.5.0
    depends_on:
      - zookeeper
    ports:
      - "9092:9092"
    environment:
      KAFKA_BROKER_ID: 1
      KAFKA_ZOOKEEPER_CONNECT: zookeeper:2181
      KAFKA_ADVERTISED_LISTENERS: PLAINTEXT://kafka:29092,PLAINTEXT_HOST://localhost:9092
      KAFKA_LISTENER_SECURITY_PROTOCOL_MAP: PLAINTEXT:PLAINTEXT,PLAINTEXT_HOST:PLAINTEXT
      KAFKA_INTER_BROKER_LISTENER_NAME: PLAINTEXT
      KAFKA_OFFSETS_TOPIC_REPLICATION_FACTOR: 1
      KAFKA_AUTO_CREATE_TOPICS_ENABLE: "true"
    healthcheck:
      test: ["CMD", "kafka-topics", "--bootstrap-server", "localhost:9092", "--list"]
      interval: 10s
      timeout: 10s
      retries: 10

  # ─── Kafka UI (para debugging) ──────────────────────────────
  kafka-ui:
    image: provectuslabs/kafka-ui:latest
    ports:
      - "8080:8080"
    environment:
      KAFKA_CLUSTERS_0_NAME: local
      KAFKA_CLUSTERS_0_BOOTSTRAPSERVERS: kafka:29092
    depends_on:
      - kafka

  # ─── Backend API ─────────────────────────────────────────────
  backend:
    build:
      context: ./backend
      dockerfile: Dockerfile
    ports:
      - "8000:8000"
    volumes:
      - ./backend:/app
      - ./data:/app/data
      - ./models:/app/models
    environment:
      DATABASE_URL: postgresql://recsys:recsys_dev@postgres:5432/recommendations
      REDIS_URL: redis://redis:6379/0
      KAFKA_BOOTSTRAP_SERVERS: kafka:29092
      ENVIRONMENT: development
      PYTHONUNBUFFERED: 1
    depends_on:
      postgres:
        condition: service_healthy
      redis:
        condition: service_healthy
      kafka:
        condition: service_healthy
    command: >
      sh -c "
        python scripts/seed_database.py &&
        python scripts/warmup_features.py &&
        uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
      "

  # ─── Kafka Event Consumer (worker separado) ─────────────────
  event-worker:
    build:
      context: ./backend
      dockerfile: Dockerfile
    volumes:
      - ./backend:/app
      - ./data:/app/data
      - ./models:/app/models
    environment:
      DATABASE_URL: postgresql://recsys:recsys_dev@postgres:5432/recommendations
      REDIS_URL: redis://redis:6379/0
      KAFKA_BOOTSTRAP_SERVERS: kafka:29092
      PYTHONUNBUFFERED: 1
    depends_on:
      postgres:
        condition: service_healthy
      redis:
        condition: service_healthy
      kafka:
        condition: service_healthy
    command: python -m app.workers.event_consumer

  # ─── Frontend Web ───────────────────────────────────────────
  frontend:
    build:
      context: ./frontend
      dockerfile: Dockerfile
    ports:
      - "3000:3000"
    volumes:
      - ./frontend/src:/app/src
    environment:
      VITE_API_URL: http://localhost:8000
    depends_on:
      - backend

  # ─── Entrenamiento del modelo (one-shot, se corre manual) ──
  trainer:
    build:
      context: ./backend
      dockerfile: Dockerfile
    volumes:
      - ./backend:/app
      - ./data:/app/data
      - ./models:/app/models
    environment:
      DATABASE_URL: postgresql://recsys:recsys_dev@postgres:5432/recommendations
      REDIS_URL: redis://redis:6379/0
    profiles:
      - training
    command: >
      sh -c "
        python scripts/generate_data.py &&
        python scripts/train_model.py &&
        python scripts/build_faiss_index.py
      "

volumes:
  postgres_data:
```

### Backend Dockerfile

```dockerfile
FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
```

### Backend requirements.txt

```
# API
fastapi==0.115.0
uvicorn[standard]==0.30.0
pydantic==2.9.0
pydantic-settings==2.5.0

# Base de datos
sqlalchemy==2.0.35
psycopg2-binary==2.9.9
alembic==1.13.0

# Feature Store
redis==5.1.0

# Message Queue
kafka-python-ng==2.2.2

# ML / Modelo
torch==2.4.0
--extra-index-url https://download.pytorch.org/whl/cpu
faiss-cpu==1.8.0
numpy==1.26.4
scikit-learn==1.5.2

# Datos
pandas==2.2.3
Faker==30.0.0
Pillow==10.4.0
requests==2.32.3

# Utilidades
python-dotenv==1.0.1
httpx==0.27.0
```

### Frontend Dockerfile

```dockerfile
FROM node:20-alpine

WORKDIR /app

COPY package.json package-lock.json* ./
RUN npm install

COPY . .

EXPOSE 3000

CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0", "--port", "3000"]
```

### Frontend package.json

```json
{
  "name": "recommendation-feed",
  "private": true,
  "version": "1.0.0",
  "type": "module",
  "scripts": {
    "dev": "vite",
    "build": "vite build",
    "preview": "vite preview"
  },
  "dependencies": {
    "react": "^18.3.1",
    "react-dom": "^18.3.1",
    "axios": "^1.7.7",
    "react-icons": "^5.3.0",
    "framer-motion": "^11.5.0"
  },
  "devDependencies": {
    "@vitejs/plugin-react": "^4.3.1",
    "vite": "^5.4.8",
    "tailwindcss": "^3.4.13",
    "postcss": "^8.4.47",
    "autoprefixer": "^10.4.20",
    "@types/react": "^18.3.8"
  }
}
```

---

## Datos Sintéticos

La clave del POC es tener suficientes datos realistas para que el scroll se sienta real y la adaptación sea visible. El generador debe producir datos con sesgos claros para que el algoritmo tenga patrones reales que aprender.

### Volumen de datos

| Entidad | Cantidad | Justificación |
|---|---|---|
| Categorías | 12 | Suficientes para diversidad visible |
| Creadores | 200 | Variedad de fuentes |
| Contenido (items) | 5,000 | Feed largo sin repetición |
| Usuarios de prueba | 50 | Distintos "arquetipos" de comportamiento |
| Interacciones históricas | 500,000 | ~10,000 por usuario, suficiente para entrenar |
| Imágenes de contenido | 5,000 | Una por item (placeholder con categoría visible) |

### Categorías

```python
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
```

### Arquetipos de usuario (para generar interacciones con sesgo)

Cada usuario de prueba tiene preferencias marcadas para que la adaptación sea obvia al interactuar:

```python
USER_ARCHETYPES = [
    {
        "name": "Foodie Tech",
        "preferences": {"cocina": 0.40, "tech": 0.35, "ciencia": 0.15, "otros": 0.10},
        "behavior": {"avg_session_min": 15, "like_rate": 0.12, "share_rate": 0.03}
    },
    {
        "name": "Fitness Bro",
        "preferences": {"fitness": 0.45, "deportes": 0.25, "cocina": 0.15, "otros": 0.15},
        "behavior": {"avg_session_min": 8, "like_rate": 0.08, "share_rate": 0.05}
    },
    {
        "name": "Creative Soul",
        "preferences": {"arte": 0.35, "musica": 0.30, "moda": 0.20, "otros": 0.15},
        "behavior": {"avg_session_min": 20, "like_rate": 0.15, "share_rate": 0.04}
    },
    {
        "name": "Gamer",
        "preferences": {"gaming": 0.50, "tech": 0.25, "humor": 0.15, "otros": 0.10},
        "behavior": {"avg_session_min": 25, "like_rate": 0.10, "share_rate": 0.02}
    },
    {
        "name": "Explorer",
        "preferences": {"viajes": 0.35, "cocina": 0.20, "arte": 0.20, "ciencia": 0.15, "otros": 0.10},
        "behavior": {"avg_session_min": 12, "like_rate": 0.11, "share_rate": 0.06}
    },
]
# Generar 10 usuarios por arquetipo = 50 usuarios
# Cada usuario tiene variación aleatoria sobre su arquetipo base
```

### Generación de contenido

Cada item de contenido debe tener:

```python
content_item = {
    "content_id": "c_00001",
    "creator_id": "creator_042",
    "category": "cocina",
    "title": "Pasta carbonara en 10 minutos",
    "description": "La receta más fácil y deliciosa",
    "hashtags": ["#receta", "#pasta", "#cocina"],
    "duration_sec": 18,            # Normal: μ=20, σ=8, min=5, max=60
    "language": "es",
    "quality_score": 0.75,         # Simula contenido bueno/malo
    "upload_timestamp": "2024-01-15T14:30:00Z",
    "image_url": "/static/images/c_00001.jpg",
}
```

### Templates de títulos por categoría

Para que el contenido se sienta realista, usar templates aleatorios por categoría:

```python
TITLE_TEMPLATES = {
    "cocina": [
        "{plato} en {n} minutos", "Receta secreta de {plato}",
        "Cómo hacer {plato} como un chef", "{plato} fácil para principiantes",
        "El mejor {plato} que vas a probar", "{n} recetas con {ingrediente}",
    ],
    "tech": [
        "{gadget}: review completo", "{n} trucos de {app} que no conocías",
        "Por qué me cambié a {producto}", "{lenguaje} vs {lenguaje}: cuál es mejor",
        "Automatiza tu {tarea} con {herramienta}", "Setup tour {año}",
    ],
    "fitness": [
        "Rutina de {parte} en {n} minutos", "{n} ejercicios para {objetivo}",
        "Transformación {n} semanas", "Error #1 que cometes en {ejercicio}",
        "Rutina full body sin equipo", "Cómo mejorar tu {métrica}",
    ],
    "gaming": [
        "{juego}: guía para principiantes", "Top {n} mejores {género} de {año}",
        "{juego} gameplay sin comentarios", "Cómo subir de rango en {juego}",
        "Review: ¿vale la pena {juego}?", "Build OP para {personaje}",
    ],
    # ... templates para las 12 categorías
}
```

### Generación de imágenes placeholder

Para que el feed se vea visual y sea distinguible por categoría, generar imágenes placeholder con Pillow:

```python
# Cada imagen: 400x500 px (aspect ratio tipo Instagram)
# Color de fondo: color de la categoría (con gradiente sutil)
# Texto: ícono emoji de la categoría (grande, centrado)
# Subtexto: título del contenido en blanco (más pequeño, abajo)
# Borde inferior: barra con el nombre de la categoría

from PIL import Image, ImageDraw, ImageFont

CATEGORY_EMOJIS = {
    "cocina": "🍳", "tech": "💻", "fitness": "💪", "humor": "😂",
    "musica": "🎵", "viajes": "✈️", "gaming": "🎮", "moda": "👗",
    "ciencia": "🔬", "deportes": "⚽", "arte": "🎨", "finanzas": "💰",
}

def generate_placeholder_image(content_id, title, category, category_color, output_path):
    img = Image.new('RGB', (400, 500), color=category_color)
    draw = ImageDraw.Draw(img)

    # Emoji grande centrado
    emoji = CATEGORY_EMOJIS.get(category, "📱")
    draw.text((160, 150), emoji, fill="white", font_size=80)

    # Título del contenido
    draw.text((20, 350), title[:40], fill="white", font_size=18)

    # ID del contenido (para debugging)
    draw.text((20, 460), content_id, fill=(255, 255, 255, 128), font_size=12)

    # Barra de categoría abajo
    draw.rectangle([(0, 480), (400, 500)], fill="rgba(0,0,0,0.3)")
    draw.text((10, 482), category.upper(), fill="white", font_size=14)

    img.save(output_path, "JPEG", quality=85)
```

### Generación de interacciones históricas

Las interacciones deben seguir los sesgos del arquetipo para que el modelo aprenda patrones reales:

```python
def generate_interactions(user, content_items, n_interactions=10000):
    interactions = []
    for _ in range(n_interactions):
        # Elegir categoría con probabilidad sesgada al arquetipo
        category = weighted_random_choice(user["preferences"])
        item = random_item_from_category(content_items, category)

        # Watch time proporcional a afinidad
        affinity = user["preferences"].get(item["category"], 0.05)
        watch_pct = np.clip(np.random.beta(affinity * 10, (1 - affinity) * 5), 0, 1)

        # Acciones basadas en watch_pct y rates del arquetipo
        did_like = watch_pct > 0.7 and random.random() < user["behavior"]["like_rate"] * (1 + affinity)
        did_share = watch_pct > 0.8 and random.random() < user["behavior"]["share_rate"] * (1 + affinity)
        did_skip = watch_pct < 0.15

        interactions.append({
            "user_id": user["user_id"],
            "content_id": item["content_id"],
            "category": item["category"],
            "watch_pct": round(watch_pct, 3),
            "watch_duration_ms": int(watch_pct * item["duration_sec"] * 1000),
            "did_like": did_like,
            "did_share": did_share,
            "did_skip": did_skip,
            "timestamp": random_timestamp_last_30_days(),
        })
    return interactions
```

### Script generate_data.py debe:

1. Generar las 12 categorías → `data/synthetic/categories.json`
2. Generar 200 creadores (nombre via Faker, bio, follower_count) → `data/synthetic/creators.json`
3. Generar 5,000 items de contenido con títulos de templates → `data/synthetic/content.json`
4. Generar 5,000 imágenes placeholder (400x500) → `data/images/`
5. Generar 50 usuarios (10 por arquetipo, con variación aleatoria) → `data/synthetic/users.json`
6. Generar 500,000 interacciones históricas con sesgos → `data/synthetic/interactions.json`
7. Imprimir estadísticas: distribución de interacciones por categoría por arquetipo
8. Debe ser idempotente: si los archivos ya existen, no regenerar (flag `--force` para forzar)

---

## Captura de Interacciones (Event Tracking)

### Tipos de eventos

| Evento | Descripción | Señal |
|--------|-------------|-------|
| `impression` | Contenido apareció en pantalla | Neutral |
| `view` | Usuario lo vio (con duración en ms) | Positiva |
| `like` | Dio like | Positiva fuerte |
| `share` | Compartió | Positiva muy fuerte |
| `save` | Guardó | Positiva fuerte |
| `skip` | Scroll rápido (<1s de visualización) | Negativa |
| `not_interested` | Acción explícita negativa | Negativa fuerte |

### Estructura de un evento

```json
{
  "event_id": "uuid-v4",
  "user_id": "u_12345",
  "content_id": "c_98765",
  "event_type": "view",
  "timestamp": 1709312400000,
  "metadata": {
    "watch_duration_ms": 14200,
    "video_duration_ms": 15000,
    "scroll_position": 3,
    "source": "for_you_feed",
    "device": "web",
    "session_id": "sess_abc123"
  }
}
```

### Frontend: useFeedTracker hook

- IntersectionObserver en cada ContentCard (threshold: [0, 0.5, 1.0])
- 50% visible = "visto", registrar timestamp de inicio + emitir `impression`
- Al salir del viewport → calcular duración → emitir `view` con `watch_duration_ms`
- Si duración < 1000ms → emitir `skip` adicional
- Buffer de eventos en memoria, flush cada 3 segundos
- Flush en `visibilitychange` y `beforeunload`
- Retry: si POST falla, devolver eventos al buffer

### Backend: POST /events/batch

- Recibe array de eventos, responde 200 inmediato
- Background task: publicar cada evento en Kafka topic `user_interactions` (key = user_id)
- Kafka consumer (`event_consumer.py`):
  - Lee de `user_interactions`
  - Actualiza feature store online (Redis) en tiempo real
  - Almacena evento crudo en PostgreSQL (tabla `interactions`)

---

## Feature Store

### Feature Store Online (Redis)

Actualización en tiempo real con cada evento de Kafka.

| Key pattern | Type | Descripción | TTL |
|---|---|---|---|
| `user:{id}:counts_24h` | Hash | Contadores (likes, shares, views, skips) | 24h |
| `user:{id}:recent_views` | List | Últimos 200 content_ids vistos | — |
| `user:{id}:recent_events` | List | Últimos 50 eventos como JSON (para afinidades recientes) | — |
| `user:{id}:avg_watch_pct` | String | Media móvil exponencial (alpha=0.1) | — |
| `user:{id}:category_affinity` | Sorted Set | Score acumulado por categoría (historial largo plazo) | — |
| `user:{id}:embedding` | String (JSON) | Vector de 128 dimensiones | — |
| `user:{id}:skip_categories` | Sorted Set | Categorías que skipea | — |
| `item:{id}:stats` | Hash | Contadores globales del item | — |

Operaciones por tipo de evento:

```python
if event_type == "like":
    redis.hincrby(f"user:{uid}:counts_24h", "likes", 1)
    redis.zincrby(f"user:{uid}:category_affinity", 1.0, category)

elif event_type == "share":
    redis.hincrby(f"user:{uid}:counts_24h", "shares", 1)
    redis.zincrby(f"user:{uid}:category_affinity", 1.5, category)

elif event_type == "view":
    redis.lpush(f"user:{uid}:recent_views", content_id)
    redis.ltrim(f"user:{uid}:recent_views", 0, 199)
    update_moving_avg(f"user:{uid}:avg_watch_pct", watch_pct, alpha=0.1)

elif event_type == "skip":
    redis.zincrby(f"user:{uid}:category_affinity", -0.3, category)

elif event_type == "not_interested":
    redis.zincrby(f"user:{uid}:category_affinity", -2.0, category)

# Siempre:
redis.hincrby(f"item:{cid}:stats", f"{event_type}_count", 1)

# Almacenar evento reciente como JSON (para get_recent_affinities)
event_record = json.dumps({"event_type": event_type, "category": category, ...})
redis.lpush(f"user:{uid}:recent_events", event_record)
redis.ltrim(f"user:{uid}:recent_events", 0, 49)  # Mantener últimos 50
```

Usar `pipeline()` para leer todas las features en una sola llamada.

### Afinidades Recientes (get_recent_affinities)

Además de las afinidades históricas acumuladas en el sorted set `category_affinity`, el feature store puede computar afinidades **recientes** basadas únicamente en los últimos 50 eventos almacenados en `recent_events`. Este método acepta `custom_weights` para sobreescribir los pesos por defecto:

```python
def get_recent_affinities(self, user_id, limit=50, custom_weights=None):
    weights = custom_weights if custom_weights is not None else AFFINITY_WEIGHTS
    raw = self.r.lrange(f"user:{user_id}:recent_events", 0, limit - 1)
    affinities = {cat: 0.0 for cat in CATEGORY_IDS}
    for entry in raw:
        event = json.loads(entry)
        event_type = event.get("event_type", "")
        category = event.get("category", "")
        if category in affinities and event_type in weights:
            affinities[category] += weights[event_type]
    return affinities
```

Esto permite al recommender mezclar afinidades históricas y recientes con elasticidad configurable.

### Feature Store Offline

- Generado desde interacciones históricas para entrenamiento
- Cada fila = (user, item, features, labels)
- Labels: `did_like`, `did_share`, `did_watch_complete` (>0.8), `did_skip` (<0.15)

### warmup_features.py debe:

1. Leer interacciones históricas de `data/synthetic/interactions.json`
2. Computar las features agregadas por usuario
3. Cargar todas las afinidades de categoría en Redis sorted sets
4. Cargar contadores de items en Redis hashes
5. Cargar embeddings pre-calculados (del entrenamiento) en Redis
6. Log: features cargadas por usuario

---

## Generación de Candidatos (Two-Tower Model + FAISS)

### Two-Tower Model

```python
class TwoTowerModel(nn.Module):
    def __init__(self, n_users, n_items, embed_dim=128):
        super().__init__()
        self.user_tower = nn.Sequential(
            nn.Embedding(n_users, 256),
            nn.Linear(256, embed_dim),
            nn.ReLU(),
            nn.Linear(embed_dim, embed_dim),
            nn.LayerNorm(embed_dim)
        )
        self.item_tower = nn.Sequential(
            nn.Embedding(n_items, 256),
            nn.Linear(256, embed_dim),
            nn.ReLU(),
            nn.Linear(embed_dim, embed_dim),
            nn.LayerNorm(embed_dim)
        )

    def forward(self, user_id, item_id):
        user_emb = self.user_tower(user_id)
        item_emb = self.item_tower(item_id)
        return torch.cosine_similarity(user_emb, item_emb)
```

Entrenamiento: contrastive learning con pares positivos (like/watch_complete) y negativos (skip).

### FAISS Index

- `IndexFlatIP` (inner product) — exacto, suficiente para 5K items
- Almacena item embeddings pre-calculados
- Retorna ~200 candidatos más cercanos al user embedding
- Build: `scripts/build_faiss_index.py`

### Ciclos de actualización

| Componente | Frecuencia |
|---|---|
| Features en Redis | Tiempo real (cada evento) |
| User embedding para candidatos | Cada request (recalcular del category_affinity) |
| Item embeddings (FAISS) | Pre-calculados al iniciar |
| Modelo de ranking (pesos) | Manual (re-entrenar) |

---

## Modelo de Ranking Multi-Task

### Arquitectura

```
[user_features (64d)] ──┐
                         ├──→ Shared Layers (256→128, ReLU, BN, Dropout)
[item_features (64d)] ───┤              │
                         │    ┌─────────┼─────────┐
[context_features (16d)]─┘    ▼         ▼         ▼
                         Like Tower  Share Tower  Watch Tower
                         (128→64→1)  (128→64→1)  (128→64→1)
                            │           │           │
                         P(like)     P(share)   P(watch)
```

### Score final

```
score = 0.30 * P(watch_complete) + 0.25 * P(like) + 0.30 * P(share) - 0.15 * P(skip)
```

### Entrenamiento (train_model.py)

1. Cargar interacciones de `data/synthetic/interactions.json`
2. Construir features numéricas por user y por item
3. Split train/val 80/20
4. Entrenar Two-Tower model (20 epochs, contrastive loss)
5. Entrenar Ranking model (30 epochs, multi-task BCE)
6. Guardar en `models/trained/two_tower.pt` y `models/trained/ranking_model.pt`
7. Log: loss por epoch, métricas de validación (AUC, precision@20)

---

## Elasticity Blending (Adaptación en Tiempo Real)

El sistema usa dos capas de afinidades para personalizar el feed:

1. **Afinidades históricas** (largo plazo): Acumuladas en el sorted set `category_affinity` de Redis. Crecen lentamente con cada interacción procesada por el event consumer. Reflejan el perfil a largo plazo del usuario.

2. **Afinidades recientes** (corto plazo): Computadas on-the-fly de los últimos 50 eventos en `recent_events`. Reflejan las interacciones de la sesión actual. Aceptan custom weights por tipo de señal.

El parámetro **elasticity** (0-100) controla la mezcla:

```
α = elasticity / 100
effective = (1 - α) × normalize(historical) + α × normalize(recent)
```

- `elasticity = 0` → Feed depende 100% del perfil histórico (lento, estable)
- `elasticity = 50` → Balance 50/50 entre historial y sesión actual
- `elasticity = 100` → Feed depende 100% de las últimas interacciones (máxima reactividad)

Ambas capas se normalizan a [0,1] antes de mezclar para que tengan escalas comparables. Si no hay eventos recientes con señal, se usa 100% historial como fallback.

### Signal Weights configurables

Los pesos de cada tipo de señal se pueden ajustar dinámicamente:

| Señal | Default (API) | Default (Frontend) | Rango |
|---|---|---|---|
| like | 1.0 | 3.0 | 0–10 |
| share | 1.5 | 5.0 | 0–10 |
| save | 1.0 | 3.0 | 0–10 |
| skip | -0.3 | -0.5 | -10–0 |
| impression | 0.0 | 0.0 | -1–1 |
| view | 0.0 | 0.0 | -1–1 |

**Nota:** El frontend usa defaults más agresivos que el API para que la demo sea más impactante. Los defaults del API son más conservadores para uso programático.

### Score final del recommender

El score final combina tres señales:

```
final_score = 0.6 × affinity_score + 0.25 × ml_score + 0.15 × quality
```

Donde `affinity_score` se calcula de las **afinidades efectivas** (blended), `ml_score` viene del modelo multi-task de ranking, y `quality` es el quality_score del contenido.

---

## Re-ranking

1. **Filtrar ya visto**: Excluir `recent_views` del usuario (últimos 200 items)
2. **Diversidad (MMR)**: `adjusted = (1 - diversity_weight) * score - diversity_weight * category_penalty`
3. **Fatiga de creador**: Máximo 2 items del mismo creador por batch
4. **Exploración**: 15% de items son aleatorios de categorías no dominantes (para descubrir nuevos intereses)
5. **Límite de categoría**: Máximo 40% del batch puede ser de la misma categoría

---

## API Endpoints

| Method | Path | Descripción |
|---|---|---|
| `GET` | `/health` | Status del sistema |
| `GET` | `/feed/{user_id}?page=1&size=6&elasticity=50&w_like=1.0&...` | Feed personalizado con elasticity y signal weights |
| `GET` | `/users` | Lista de usuarios agrupados por arquetipo (para UserSelector) |
| `POST` | `/events/batch` | Recibir interacciones |
| `GET` | `/debug/user/{user_id}/features` | Features actuales (para DebugPanel) |
| `GET` | `/debug/user/{user_id}/affinity?elasticity=50&w_like=1.0&...` | Afinidades raw + effective blended |
| `GET` | `/content/{content_id}` | Metadata de un contenido |
| `GET` | `/static/images/{filename}` | Imágenes estáticas |

### GET /feed/{user_id} — parámetros

| Parámetro | Tipo | Default | Rango | Descripción |
|---|---|---|---|---|
| `page` | int | 1 | ≥1 | Página de paginación |
| `size` | int | 6 | 1–50 | Items por batch (tamaño configurable) |
| `elasticity` | float | 50.0 | 0–100 | Peso de afinidades recientes vs históricas |
| `w_like` | float | 1.0 | 0–10 | Peso de señal "like" en afinidades recientes |
| `w_share` | float | 1.5 | 0–10 | Peso de señal "share" |
| `w_save` | float | 1.0 | 0–10 | Peso de señal "save" |
| `w_skip` | float | -0.3 | -10–0 | Peso de señal "skip" |
| `w_impression` | float | 0.0 | -1–1 | Peso de señal "impression" |
| `w_view` | float | 0.0 | -1–1 | Peso de señal "view" |

### GET /feed/{user_id} — flujo interno

1. Obtener user features de Redis (~2ms) → afinidades históricas (category_affinity sorted set)
2. Si elasticity > 0: computar afinidades recientes (últimos 50 eventos con custom weights)
3. Mezclar afinidades: `effective = (1 - α) × normalize(historical) + α × normalize(recent)` donde `α = elasticity / 100`
4. Calcular user embedding (de las afinidades **efectivas**)
5. Generar 200 candidatos por affinity-weighted sampling (+ FAISS fallback)
6. Filtrar ya vistos
7. Obtener item features de Redis (~10ms batch)
8. Ranking model → scores (~15ms)
9. Combinar: `0.6 × affinity_score + 0.25 × ml_score + 0.15 × quality`
10. Re-ranking diversidad + exploración (~5ms)
11. Paginar y retornar batch de `size` items

### GET /feed response

```json
{
  "user_id": "u_001",
  "items": [
    {
      "content_id": "c_01234",
      "title": "Pasta carbonara en 10 minutos",
      "category": "cocina",
      "category_color": "#FF6B35",
      "creator": {"id": "creator_042", "name": "Chef María"},
      "image_url": "/static/images/c_01234.jpg",
      "duration_sec": 18,
      "score": 0.87,
      "reason": "category_affinity"
    }
  ],
  "debug": {
    "candidates_generated": 200,
    "after_filtering": 165,
    "latency_ms": 32,
    "elasticity": 50.0
  }
}
```

### GET /debug/user/{user_id}/affinity response

Acepta los mismos parámetros de elasticity y signal weights que `/feed`. Retorna afinidades raw (acumulado histórico) y effective (blended con recientes):

```json
{
  "user_id": "u_001",
  "affinities": [
    {"category": "cocina", "score": 12.5, "color": "#FF6B35"},
    {"category": "tech", "score": 8.3, "color": "#4ECDC4"},
    {"category": "deportes", "score": -2.1, "color": "#90EE90"}
  ],
  "effective_affinities": [
    {"category": "cocina", "score": 78.3, "color": "#FF6B35"},
    {"category": "humor", "score": 62.1, "color": "#FFA07A"},
    {"category": "tech", "score": 45.0, "color": "#4ECDC4"}
  ],
  "recent_events": [
    {"event_type": "like", "content_id": "c_00123", "category": "cocina", "ago_sec": 5},
    {"event_type": "skip", "content_id": "c_00456", "category": "deportes", "ago_sec": 8}
  ],
  "session_stats": {
    "items_seen": 35,
    "likes_given": 4,
    "skips": 12,
    "session_duration_sec": 180
  }
}
```

---

## Frontend

### Estado global (App.jsx)

El componente raíz maneja el estado de configuración que afecta tanto al Feed como al DebugPanel:

```javascript
const DEFAULT_SIGNAL_WEIGHTS = {
  like: 3.0,      // Peso alto: interacción explícita fuerte
  share: 5.0,     // Peso máximo: señal más fuerte de afinidad
  save: 3.0,      // Peso alto: intención de consumo futuro
  skip: -0.5,     // Penalización leve: scroll rápido
  impression: 0.0, // Deshabilitado: genera ruido en batches pequeños
  view: 0.0,       // Deshabilitado: genera ruido en batches pequeños
};

// Estado:
// - userId (null | string)
// - elasticity (0-100, default 70) — cuánto pesan las interacciones recientes
// - batchSize (2-20, default 6) — items por página
// - signalWeights (objeto con pesos por tipo de interacción)
```

**Nota sobre defaults para demo:** Los defaults están afinados para que la adaptación sea visible rápidamente. Elasticity 70 da más peso a las interacciones recientes. Batch size 6 permite que pocas interacciones cambien el siguiente batch. Impression y view en 0 evitan que el mero scroll cuente como señal de interés.

### Componentes

#### Feed.jsx
- Layout: **single column** (`max-w-lg mx-auto`, `space-y-4`) — un post por fila para evitar impresiones falsas en cards adyacentes
- Scroll infinito vertical (cargar `batchSize` items por página, default 6)
- Al llegar al fondo → GET `/feed/{user_id}?page=N+1&size={batchSize}&elasticity={elasticity}&w_like=...`
- Pasa todos los parámetros de configuración al API: elasticity, batchSize, signalWeights
- Se resetea completamente cuando cambia userId o cualquier parámetro de configuración
- Cada ContentCard observada con IntersectionObserver

#### ContentCard.jsx
- Imagen placeholder con aspect ratio **16:9** (`aspect-[16/9]`) — más compacto para single column
- Badge de categoría con su color (de `category_color` del API)
- Badge "Explorar" opcional cuando `reason === "exploration"` (items de exploración del reranker)
- Título y nombre del creador + duración
- InteractionBar debajo
- Animación de entrada con Framer Motion: fade in + slide up (delay por índice * 0.05s)

#### InteractionBar.jsx
- Botones: ❤ Like | → Share | ★ Save | ⊘ Not Interested
- Click → emitir evento al tracker + feedback visual (cambio de color, animación con Framer Motion whileTap)
- Estado local para toggle de like/save (filled vs outline)

#### DebugPanel.jsx (panel lateral derecho, siempre visible en lg+)
- Polling cada 3 segundos a `GET /debug/user/{user_id}/affinity` con parámetros de config
- **Custom RangeSlider**: componente con track fill visible + thumb circle arrastrable usando div overlays sobre input[type=range] nativo invisible. Esto resuelve la inconsistencia cross-browser de estilar sliders nativos con CSS.
- Secciones:
  1. **Panel de configuración** (colapsable con toggle):
     - **Elasticidad** (0-100, step 5): slider con color-coding (azul→cyan→amarillo→naranja→rojo según intensidad)
     - **Tamaño de batch** (2-20): items por carga de feed
     - **Signal weights**: sliders individuales para like, share, save, skip, view, impression con colores por tipo (verde positivo, rojo negativo, gris neutro)
  2. **Afinidades por categoría**: Toggle entre "Lo que usa el Feed" (effective, blended) y "Historial Acumulado" (raw). Barras horizontales animadas con Framer Motion, color de categoría, score numérico
  3. **Últimas interacciones**: Lista de los últimos 10 eventos con ícono del tipo (❤ like, → share, ★ save, ↓ skip, 👁 view, ⊘ not_interested)
  4. **Stats de sesión**: Items vistos (24h), likes dados, skips

#### UserSelector.jsx
- Dropdown con los 50 usuarios de prueba, agrupados por arquetipo (optgroup)
- Al cambiar → recargar feed completo para ese usuario
- Badge con el arquetipo del usuario seleccionado

### Experiencia de demo esperada

1. Abrir `http://localhost:3000`
2. Seleccionar un usuario (ej: "Gamer") del dropdown
3. Feed muestra contenido sesgado al arquetipo con algo de diversidad (exploración)
4. Subir elasticidad a 80-90% en el panel de configuración
5. Empezar a dar like/save a contenido de "Humor" y scrollear rápido el de "Gaming"
6. En el DebugPanel con "Lo que usa el Feed" activo:
   - Barra de "Humor" crece rápidamente
   - Barra de "Gaming" disminuye
7. Scroll down para pedir más contenido (solo 6 items por batch)
8. Nuevo batch: proporcionalmente más "Humor", menos "Gaming" — el cambio es visible en 1-2 scrolls
9. Ajustar signal weights para experimentar: subir share a 8.0, bajar like a 1.0
10. Cambiar a otro usuario → feed totalmente diferente según su arquetipo

---

## Comandos de Operación

### Setup inicial (una vez)

```bash
cd recommendation-poc

# 1. Generar datos sintéticos y entrenar modelo
docker compose --profile training run trainer

# 2. Levantar todo
docker compose up -d

# Servicios:
# Frontend:     http://localhost:3000
# Backend API:  http://localhost:8000
# API Docs:     http://localhost:8000/docs  (Swagger)
# Kafka UI:     http://localhost:8080
```

### Comandos útiles

```bash
# Ver logs
docker compose logs -f
docker compose logs -f backend event-worker

# Re-entrenar el modelo
docker compose --profile training run trainer

# Reset completo
docker compose down -v
docker compose --profile training run trainer
docker compose up -d

# Inspeccionar Redis
docker compose exec redis redis-cli
> ZREVRANGE user:u_001:category_affinity 0 -1 WITHSCORES
> HGETALL user:u_001:counts_24h
> LRANGE user:u_001:recent_views 0 9
> LRANGE user:u_001:recent_events 0 4

# Inspeccionar PostgreSQL
docker compose exec postgres psql -U recsys -d recommendations
> SELECT category, COUNT(*) FROM content GROUP BY category;
> SELECT user_id, COUNT(*) FROM interactions GROUP BY user_id LIMIT 10;

# Ver topics de Kafka
docker compose exec kafka kafka-topics --bootstrap-server localhost:9092 --list
```

---

## Documentación adicional

- **`docs/personalization-diagram.html`** — Diagrama interactivo HTML self-contained (sin dependencias externas) con 6 tabs que explican todo el pipeline de personalización: Flow Overview, Feature Store, Candidates, Ranking Model, Re-ranking, y un Affinity Simulator interactivo. Abrir directamente en un navegador.

---

## Orden de Implementación

1. **`scripts/generate_data.py`** — Datos sintéticos (usuarios, contenido, imágenes, interacciones)
2. **`app/db/`** — Modelos SQLAlchemy + conexión PostgreSQL
3. **`scripts/seed_database.py`** — Poblar la DB
4. **`app/core/feature_store.py`** — Feature store con Redis (incluyendo `get_recent_affinities`)
5. **`scripts/warmup_features.py`** — Pre-popular Redis con features históricas
6. **`scripts/train_model.py`** — Entrenar Two-Tower y Ranking model
7. **`scripts/build_faiss_index.py`** — Construir índice FAISS
8. **`app/core/candidate_gen.py`** — Generación de candidatos (affinity-weighted + FAISS)
9. **`app/core/ranking_model.py`** — Cargar y servir modelo de ranking
10. **`app/core/reranker.py`** — Lógica de re-ranking (MMR + exploración + creator fatigue)
11. **`app/core/recommender.py`** — Orquestador con elasticity blending
12. **`app/api/routes/feed.py`** — Endpoint de feed + users + content
13. **`app/api/routes/events.py`** — Endpoint de eventos + Kafka producer
14. **`app/api/routes/debug.py`** — Endpoints de debug con effective + raw affinities
15. **`app/workers/event_consumer.py`** — Kafka consumer (actualiza Redis + PostgreSQL)
16. **Frontend**: Feed (single column) → ContentCard (16:9) → InteractionBar → useFeedTracker → DebugPanel (config sliders + effective/raw toggle) → UserSelector
17. **Docker**: Dockerfiles, docker-compose.yml (8 servicios, Kafka como infraestructura Docker)
18. **Testing e2e**: Scrollear, interactuar, verificar adaptación rápida con elasticidad alta

**Nota:** No se incluye carpeta `tests/` ni `kafka/` en el proyecto. Las pruebas son manuales (POC scope). Kafka corre como servicios Docker (kafka + zookeeper), sin código custom — el producer está en `events.py` y el consumer en `event_consumer.py`.
