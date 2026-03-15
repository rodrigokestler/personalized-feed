from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.routes import debug, events, feed, health
from app.db.database import Base, engine

Base.metadata.create_all(bind=engine)

app = FastAPI(title="Content Recommendation System", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(feed.router)
app.include_router(events.router)
app.include_router(debug.router)

app.mount("/static/images", StaticFiles(directory="data/images"), name="images")
