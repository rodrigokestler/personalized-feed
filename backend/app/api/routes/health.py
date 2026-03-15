from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_redis

router = APIRouter()


@router.get("/health")
async def health_check(db: Session = Depends(get_db)):
    checks = {"status": "ok", "postgres": "ok", "redis": "ok"}

    try:
        db.execute(text("SELECT 1"))
    except Exception:
        checks["postgres"] = "error"
        checks["status"] = "degraded"

    try:
        r = get_redis()
        r.ping()
    except Exception:
        checks["redis"] = "error"
        checks["status"] = "degraded"

    return checks
