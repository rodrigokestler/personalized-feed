from datetime import datetime

from sqlalchemy import DateTime, Float, Integer, String, Text, Boolean, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class User(Base):
    __tablename__ = "users"

    user_id: Mapped[str] = mapped_column(String(50), primary_key=True)
    username: Mapped[str] = mapped_column(String(100))
    archetype: Mapped[str] = mapped_column(String(50))
    preferences: Mapped[str] = mapped_column(Text)  # JSON string
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now()
    )


class Creator(Base):
    __tablename__ = "creators"

    creator_id: Mapped[str] = mapped_column(String(50), primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    bio: Mapped[str] = mapped_column(Text, nullable=True)
    follower_count: Mapped[int] = mapped_column(Integer, default=0)


class Content(Base):
    __tablename__ = "content"

    content_id: Mapped[str] = mapped_column(String(50), primary_key=True)
    creator_id: Mapped[str] = mapped_column(String(50), index=True)
    category: Mapped[str] = mapped_column(String(50), index=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, nullable=True)
    hashtags: Mapped[str] = mapped_column(Text, nullable=True)  # JSON list
    duration_sec: Mapped[int] = mapped_column(Integer, default=20)
    language: Mapped[str] = mapped_column(String(10), default="es")
    quality_score: Mapped[float] = mapped_column(Float, default=0.5)
    image_url: Mapped[str] = mapped_column(String(200))
    upload_timestamp: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now()
    )


class Interaction(Base):
    __tablename__ = "interactions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(50), index=True)
    content_id: Mapped[str] = mapped_column(String(50), index=True)
    category: Mapped[str] = mapped_column(String(50))
    event_type: Mapped[str] = mapped_column(String(30))
    watch_pct: Mapped[float] = mapped_column(Float, nullable=True)
    watch_duration_ms: Mapped[int] = mapped_column(Integer, nullable=True)
    did_like: Mapped[bool] = mapped_column(Boolean, default=False)
    did_share: Mapped[bool] = mapped_column(Boolean, default=False)
    did_skip: Mapped[bool] = mapped_column(Boolean, default=False)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now()
    )
