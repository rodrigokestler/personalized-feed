# Personalized Feed — Content Recommendation System POC

## Key Documents
- `docs/recommendation_system_tdd.pdf` — Technical Design Document (PRD + Architecture)
- `docs/recommendation_system_spec.md` — System Specifications (detailed implementation spec)

## Project Overview
Instagram/TikTok-style content recommendation POC. Users scroll a visual feed, interact with content
(like, skip, share), and observe real-time feed adaptation via a debug panel showing category affinities.
Three-stage funnel: Candidate Generation (Two-Tower + FAISS) -> Ranking (Multi-Task NN) -> Re-ranking (diversity/exploration).

## Tech Stack

### Backend (Python 3.11)
- **API**: FastAPI 0.115, Pydantic 2.9, uvicorn
- **ORM/DB**: SQLAlchemy 2.0, Alembic, psycopg2-binary (PostgreSQL 16)
- **Feature Store**: Redis 7 (online features, sorted sets for affinity scoring)
- **Event Streaming**: Apache Kafka 7.5 (Confluent), kafka-python-ng
- **ML**: PyTorch 2.4 (CPU), FAISS-cpu 1.8, scikit-learn, numpy
- **Data Generation**: Faker, Pillow, pandas

### Frontend
- **Framework**: React 18.3 (JSX, hooks)
- **Build**: Vite 5.4
- **Styling**: Tailwind CSS 3.4
- **HTTP**: Axios
- **Animation**: Framer Motion
- **Icons**: react-icons

### Infrastructure
- **Orchestration**: Docker Compose (8 services)
- **Database**: PostgreSQL 16 Alpine
- **Cache/Features**: Redis 7 Alpine
- **Messaging**: Kafka + Zookeeper (Confluent 7.5)
- **Debugging**: Kafka UI (Provectus)

## Architecture
- `backend/app/api/routes/` — FastAPI route handlers (feed, events, debug, health)
- `backend/app/core/` — ML pipeline (feature_store, candidate_gen, ranking_model, reranker, recommender)
- `backend/app/models/` — Pydantic schemas (events, content)
- `backend/app/db/` — SQLAlchemy ORM models + database connection
- `backend/app/workers/` — Kafka event consumer
- `backend/scripts/` — Data generation, DB seeding, model training, FAISS index building
- `frontend/src/components/` — React components (Feed, ContentCard, DebugPanel, InteractionBar, UserSelector)
- `frontend/src/hooks/` — useFeedTracker (IntersectionObserver + event buffer), useInfiniteScroll

## Implementation Order
1. Data Foundation (generate_data.py, SQLAlchemy models, seed_database.py)
2. Feature Pipeline (feature_store.py, warmup_features.py, event_consumer.py)
3. ML Models (train_model.py, build_faiss_index.py)
4. Recommendation Engine (candidate_gen, ranking_model, reranker, recommender)
5. API Layer (feed, events, debug routes)
6. Frontend (Feed, ContentCard, InteractionBar, DebugPanel, UserSelector)
7. Docker Integration + E2E testing

## Conventions

### Python (Backend)
- PEP 8, snake_case for functions/variables, PascalCase for classes
- Type hints on function signatures
- Import order: stdlib -> third-party -> local (blank line between groups)
- `async def` for route handlers
- Raise `HTTPException` in routes, let FastAPI handle serialization

### JavaScript/React (Frontend)
- Functional components only, one component per file
- PascalCase for components, camelCase for functions/variables, kebab-case for CSS classes
- React hooks for state (`useState`, `useEffect`, `useRef`), no external state library
- `.jsx` for components, `.js` for utilities/hooks

### General
- Code in English (variable names, comments), UI text in Spanish (matching content spec)
- All config via environment variables, no hardcoded secrets
- Git: conventional commits (`feat:`, `fix:`, `chore:`, `docs:`)
- Testing: pytest for backend, no frontend tests (POC scope)
