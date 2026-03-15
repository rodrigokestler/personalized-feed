# Personalized Feed — Content Recommendation System POC

Sistema de recomendación de contenido estilo Instagram/TikTok. El usuario scrollea un feed visual, interactúa con contenido (like, share, save, skip), y observa cómo el algoritmo adapta el feed en tiempo real a través de un panel de debug con afinidades por categoría.

## Demo

El sistema demuestra un pipeline de recomendación completo en tres etapas:

1. **Candidate Generation** — Selección de ~200 candidatos del catálogo de 5,000 items usando affinity-weighted sampling + FAISS
2. **Ranking** — Red neuronal multi-task (PyTorch) que predice P(like), P(share), P(watch) simultáneamente
3. **Re-ranking** — Diversidad (MMR), exploración (15% aleatorio), fatiga de creador, límite de categoría (40%)

### Adaptación en tiempo real

El feed usa un sistema de **elasticity blending** que mezcla afinidades históricas (perfil largo plazo) con afinidades recientes (últimas 50 interacciones):

```
effective = (1 - α) × historical + α × recent
donde α = elasticity / 100
```

Con elasticidad alta (70-90%), el feed se adapta visiblemente en 1-2 scrolls.

## Tech Stack

| Capa | Tecnología |
|------|-----------|
| Frontend | React 18, Vite 5, Tailwind CSS 3, Framer Motion |
| API | FastAPI (Python 3.11), Pydantic 2 |
| ML | PyTorch 2.4 (CPU), FAISS 1.8, scikit-learn |
| Feature Store | Redis 7 (sorted sets, pipelines) |
| Event Streaming | Apache Kafka (Confluent 7.5) |
| Base de datos | PostgreSQL 16, SQLAlchemy 2.0 |
| Orquestación | Docker Compose (8 servicios) |

## Requisitos

- Docker y Docker Compose
- 8GB RAM mínimo recomendado

## Setup

### 1. Generar datos y entrenar modelos (una vez, ~3-5 min)

```bash
docker compose --profile training run trainer
```

Esto genera:
- 5,000 items de contenido con imágenes placeholder
- 50 usuarios de prueba (5 arquetipos × 10)
- 500,000 interacciones históricas
- Modelo de ranking multi-task entrenado
- Índice FAISS con embeddings de items

### 2. Levantar todos los servicios

```bash
docker compose up -d
```

### 3. Abrir la app

| Servicio | URL |
|----------|-----|
| Frontend | http://localhost:3000 |
| API (Swagger) | http://localhost:8000/docs |
| Kafka UI | http://localhost:8080 |

## Uso

1. Seleccionar un usuario del dropdown (agrupados por arquetipo: Foodie, Gamer, Fitness, Creative, Explorer)
2. Abrir el panel de configuración (sidebar derecho) y subir **Elasticidad** a 80-90%
3. Dar like/save a contenido de una categoría diferente al arquetipo del usuario
4. Observar las barras de afinidad cambiar en tiempo real (tabs "Lo que usa el Feed" / "Historial Acumulado")
5. Hacer scroll — el siguiente batch refleja las nuevas preferencias

### Tipos de interacción

El sistema rastrea 7 tipos de interacción. Algunas son manuales (botones) y otras automáticas (basadas en scroll):

| Interacción | Cómo se genera | Peso default | Descripción |
|-------------|---------------|-------------|-------------|
| **Like** ❤️ | Click en botón "Me gusta" | +3.0 | Señal positiva explícita |
| **Share** 📤 | Click en botón "Compartir" | +5.0 | Señal positiva más fuerte (intención de difundir) |
| **Save** 💾 | Click en botón "Guardar" | +3.0 | Señal positiva explícita |
| **Not Interested** 🚫 | Click en botón ⊘ (último botón de cada card) | -2.0 | Señal negativa explícita, penaliza la categoría |
| **Impression** 👁️ | Automática — cuando ≥50% de la card es visible en el viewport | 0.0 | Registra que el contenido se mostró al usuario |
| **View** 📊 | Automática — cuando la card sale del viewport, registra el tiempo que estuvo visible | 0.0 | Incluye `watch_duration_ms` como metadata |
| **Skip** ⏭️ | Automática — si la card estuvo visible menos de 1 segundo antes de salir del viewport | -0.5 | Indica que el usuario scrolleó rápido sin detenerse |

**Notas:**
- Impression y View tienen peso 0 por default, por lo que no afectan las afinidades a menos que se modifiquen desde el Debug Panel.
- Skip se genera además del View cuando el tiempo visible es < 1 segundo.
- Todos los pesos son configurables en tiempo real desde el panel de "Pesos de Señales" en el sidebar.

### Configuración del Debug Panel

- **Elasticidad** (0-100): Cuánto pesan las interacciones recientes vs el historial. 0 = solo historial, 100 = solo recientes.
- **Tamaño de batch** (2-20): Items por carga de feed. Batches pequeños = adaptación más rápida.
- **Pesos de señales**: Peso de cada tipo de interacción. Controlan cuánto impacta cada acción las afinidades por categoría.
- **Tabs de afinidad**: "Lo que usa el Feed" muestra las afinidades efectivas (mezcla de historial + recientes). "Historial Acumulado" muestra los scores raw acumulados en Redis.

## Arquitectura

```
┌─────────────┐     POST /events/batch     ┌──────────┐
│   Frontend   │ ─────────────────────────> │ FastAPI  │
│  (React 18)  │ <───────────────────────── │ Backend  │
│              │     GET /feed/{user_id}    │          │
└─────────────┘                            └────┬─────┘
                                                │
                          ┌─────────────────────┼─────────────────────┐
                          │                     │                     │
                          ▼                     ▼                     ▼
                    ┌──────────┐         ┌──────────┐         ┌──────────┐
                    │  Kafka   │         │  Redis   │         │ Postgres │
                    │ (events) │         │(features)│         │  (data)  │
                    └────┬─────┘         └──────────┘         └──────────┘
                         │                     ▲
                         ▼                     │
                    ┌──────────┐               │
                    │  Event   │───────────────┘
                    │  Worker  │  (actualiza features en tiempo real)
                    └──────────┘
```

## Estructura del proyecto

```
personalized-feed/
├── backend/
│   ├── app/
│   │   ├── api/routes/      # Endpoints: feed, events, debug, health
│   │   ├── core/            # ML pipeline: feature_store, candidate_gen, ranking, reranker, recommender
│   │   ├── models/          # Pydantic schemas
│   │   ├── db/              # SQLAlchemy ORM
│   │   └── workers/         # Kafka event consumer
│   └── scripts/             # Data generation, DB seeding, model training
├── frontend/src/
│   ├── components/          # Feed, ContentCard, DebugPanel, InteractionBar, UserSelector
│   └── hooks/               # useFeedTracker (IntersectionObserver), useInfiniteScroll
├── docs/
│   ├── recommendation_system_spec.md     # Especificación detallada
│   ├── recommendation_system_tdd.docx    # Technical Design Document
│   └── personalization-diagram.html      # Diagrama interactivo del pipeline
└── docker-compose.yml                    # 8 servicios
```

## API principales

| Método | Endpoint | Descripción |
|--------|----------|-------------|
| `GET` | `/feed/{user_id}?size=6&elasticity=50&w_like=1.0...` | Feed personalizado con parámetros configurables |
| `POST` | `/events/batch` | Enviar interacciones del usuario |
| `GET` | `/debug/user/{user_id}/affinity?elasticity=50...` | Afinidades raw + effective para debug |
| `GET` | `/users` | Lista de usuarios por arquetipo |

## Comandos útiles

```bash
# Ver logs
docker compose logs -f backend event-worker

# Re-entrenar modelo
docker compose --profile training run trainer

# Reset completo
docker compose down -v
docker compose --profile training run trainer
docker compose up -d

# Inspeccionar Redis
docker compose exec redis redis-cli
> ZREVRANGE user:u_001:category_affinity 0 -1 WITHSCORES

# Inspeccionar PostgreSQL
docker compose exec postgres psql -U recsys -d recommendations
> SELECT category, COUNT(*) FROM content GROUP BY category;
```

## Documentación

- [`docs/recommendation_system_spec.md`](docs/recommendation_system_spec.md) — Especificación completa del sistema
- [`docs/recommendation_system_tdd.docx`](docs/recommendation_system_tdd.docx) — Technical Design Document (PRD + arquitectura)
- [`docs/personalization-diagram.html`](docs/personalization-diagram.html) — Diagrama interactivo del pipeline (abrir en navegador)
