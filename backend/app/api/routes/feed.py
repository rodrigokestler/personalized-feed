import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.core.recommender import get_recommender
from app.db.models import Content, User

router = APIRouter()


@router.get("/feed/{user_id}")
async def get_feed(
    user_id: str,
    page: int = 1,
    size: int = Query(default=6, ge=1, le=50),
    elasticity: float = Query(default=50.0, ge=0.0, le=100.0),
    w_like: float = Query(default=1.0, ge=0.0, le=10.0),
    w_share: float = Query(default=1.5, ge=0.0, le=10.0),
    w_save: float = Query(default=1.0, ge=0.0, le=10.0),
    w_skip: float = Query(default=-0.3, ge=-10.0, le=0.0),
    w_impression: float = Query(default=0.0, ge=-1.0, le=1.0),
    w_view: float = Query(default=0.0, ge=-1.0, le=1.0),
    w_not_interested: float = Query(default=-2.0, ge=-10.0, le=0.0),
    db: Session = Depends(get_db),
):
    signal_weights = {
        "like": w_like,
        "share": w_share,
        "save": w_save,
        "skip": w_skip,
        "impression": w_impression,
        "view": w_view,
        "not_interested": w_not_interested,
    }
    recommender = get_recommender()
    return recommender.get_feed(
        user_id,
        db,
        page=page,
        size=size,
        elasticity=elasticity,
        signal_weights=signal_weights,
    )


@router.get("/users")
async def list_users(db: Session = Depends(get_db)):
    """List all test users grouped by archetype for the UserSelector."""
    users = db.query(User).all()
    result = []
    for u in users:
        result.append({
            "user_id": u.user_id,
            "username": u.username,
            "archetype": u.archetype,
        })
    return {"users": result}


@router.get("/content/{content_id}")
async def get_content(content_id: str, db: Session = Depends(get_db)):
    item = db.query(Content).filter(Content.content_id == content_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Content not found")

    return {
        "content_id": item.content_id,
        "creator_id": item.creator_id,
        "category": item.category,
        "title": item.title,
        "description": item.description,
        "duration_sec": item.duration_sec,
        "quality_score": item.quality_score,
        "image_url": item.image_url,
    }
