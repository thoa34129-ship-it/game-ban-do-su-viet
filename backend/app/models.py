"""ORM models (§B10). Portable types only: Integer, String(n), Text, Boolean, Float, UTCDateTime, JSON.

String lengths are >= the maxima in app/content/limits.py (checked by tests/test_models_limits.py).
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.db import UTCDateTime, utcnow


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("email", name="uq_users_email"),
        UniqueConstraint("username", name="uq_users_username"),
        CheckConstraint("role IN ('player','admin')", name="ck_users_role"),
        Index("ix_users_role_active", "role", "is_active"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(254))
    username: Mapped[str] = mapped_column(String(32))
    display_name: Mapped[str] = mapped_column(String(50))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(16), default="player")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    token_version: Mapped[int] = mapped_column(Integer, default=0)
    review_session: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    last_login_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)


class Chapter(Base):
    __tablename__ = "chapters"
    __table_args__ = (UniqueConstraint("order_index", name="uq_chapters_order"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    order_index: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(150))
    subtitle: Mapped[str] = mapped_column(String(200))
    period_label: Mapped[str] = mapped_column(String(50))
    start_year: Mapped[int] = mapped_column(Integer)
    end_year: Mapped[int] = mapped_column(Integer)
    intro: Mapped[str] = mapped_column(Text)


class Location(Base):
    __tablename__ = "locations"
    __table_args__ = (
        UniqueConstraint("fragment_id", name="uq_locations_fragment"),
        Index("ix_locations_chapter", "chapter_id"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    chapter_id: Mapped[str] = mapped_column(String(64), ForeignKey("chapters.id", ondelete="CASCADE"))
    order_index: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(100))
    lon: Mapped[float] = mapped_column(Float)
    lat: Mapped[float] = mapped_column(Float)
    offset_x: Mapped[int] = mapped_column(Integer)
    offset_y: Mapped[int] = mapped_column(Integer)
    description: Mapped[str] = mapped_column(Text)
    unlock_requires: Mapped[list] = mapped_column(JSON)
    npc: Mapped[dict] = mapped_column(JSON)
    dialogue: Mapped[list] = mapped_column(JSON)
    documents: Mapped[list] = mapped_column(JSON)
    fragment_id: Mapped[str] = mapped_column(String(64))
    fragment: Mapped[dict] = mapped_column(JSON)  # {name, description}


class Event(Base):
    __tablename__ = "events"
    __table_args__ = (Index("ix_events_chapter_sort", "chapter_id", "sort_key"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    chapter_id: Mapped[str] = mapped_column(String(64), ForeignKey("chapters.id", ondelete="CASCADE"))
    location_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("locations.id", ondelete="SET NULL"), nullable=True
    )
    year: Mapped[int] = mapped_column(Integer)
    sort_key: Mapped[int] = mapped_column(Integer)
    date_label: Mapped[str] = mapped_column(String(60))
    title: Mapped[str] = mapped_column(String(150))
    summary: Mapped[str] = mapped_column(Text)
    in_timeline: Mapped[bool] = mapped_column(Boolean)
    source_note: Mapped[str] = mapped_column(Text)
    verified: Mapped[bool] = mapped_column(Boolean)


class LocationReveal(Base):
    __tablename__ = "location_reveals"
    __table_args__ = (UniqueConstraint("event_id", name="uq_location_reveals_event"),)

    location_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("locations.id", ondelete="CASCADE"), primary_key=True
    )
    event_id: Mapped[str] = mapped_column(String(64), ForeignKey("events.id", ondelete="CASCADE"), primary_key=True)
    position: Mapped[int] = mapped_column(Integer)


class Source(Base):
    __tablename__ = "sources"
    __table_args__ = (CheckConstraint("kind IN ('primary','scholarly','textbook','web')", name="ck_sources_kind"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    kind: Mapped[str] = mapped_column(String(16))
    title: Mapped[str] = mapped_column(String(300))
    author: Mapped[str] = mapped_column(String(200))
    publisher: Mapped[str | None] = mapped_column(String(200), nullable=True)
    year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


class EventSource(Base):
    # PK (event_id, position) instead of (event_id, source_id): the validator does not forbid citing the same
    # source twice, and such a body must not become an IntegrityError (500).
    __tablename__ = "event_sources"
    __table_args__ = (Index("ix_event_sources_source", "source_id"),)

    event_id: Mapped[str] = mapped_column(String(64), ForeignKey("events.id", ondelete="CASCADE"), primary_key=True)
    position: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_id: Mapped[str] = mapped_column(String(64), ForeignKey("sources.id", ondelete="RESTRICT"))
    locator: Mapped[str] = mapped_column(String(200))


class Character(Base):
    __tablename__ = "characters"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    alt_names: Mapped[list] = mapped_column(JSON)
    title: Mapped[str] = mapped_column(String(150))
    lifespan: Mapped[str | None] = mapped_column(String(50), nullable=True)
    bio: Mapped[str] = mapped_column(Text)


class EventCharacter(Base):
    __tablename__ = "event_characters"
    __table_args__ = (Index("ix_event_characters_character", "character_id"),)

    event_id: Mapped[str] = mapped_column(String(64), ForeignKey("events.id", ondelete="CASCADE"), primary_key=True)
    position: Mapped[int] = mapped_column(Integer, primary_key=True)
    character_id: Mapped[str] = mapped_column(String(64), ForeignKey("characters.id", ondelete="RESTRICT"))


class Question(Base):
    __tablename__ = "questions"
    __table_args__ = (
        CheckConstraint("type IN ('mcq','order')", name="ck_questions_type"),
        CheckConstraint("difficulty BETWEEN 1 AND 3", name="ck_questions_difficulty"),
        Index("ix_questions_chapter", "chapter_id"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    chapter_id: Mapped[str] = mapped_column(String(64), ForeignKey("chapters.id", ondelete="CASCADE"))
    location_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("locations.id", ondelete="SET NULL"), nullable=True
    )
    event_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("events.id", ondelete="RESTRICT"), nullable=True
    )
    type: Mapped[str] = mapped_column(String(8))
    prompt: Mapped[str] = mapped_column(Text)
    options: Mapped[list] = mapped_column(JSON)
    answer: Mapped[object] = mapped_column(JSON)
    hint: Mapped[str] = mapped_column(Text)
    explanation: Mapped[str] = mapped_column(Text)
    difficulty: Mapped[int] = mapped_column(Integer)
    position: Mapped[int] = mapped_column(Integer)


class Progress(Base):
    __tablename__ = "progress"
    __table_args__ = (
        UniqueConstraint("user_id", "chapter_id", name="uq_progress_user_chapter"),
        Index("ix_progress_chapter", "chapter_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"))
    chapter_id: Mapped[str] = mapped_column(String(64), ForeignKey("chapters.id", ondelete="CASCADE"))
    completed_locations: Mapped[list] = mapped_column(JSON, default=list)
    fragments: Mapped[list] = mapped_column(JSON, default=list)
    answers: Mapped[dict] = mapped_column(JSON, default=dict)
    timeline_order: Mapped[list | None] = mapped_column(JSON, nullable=True)
    completed: Mapped[bool] = mapped_column(Boolean, default=False)
    best_score: Mapped[int] = mapped_column(Integer, default=0)
    stars: Mapped[int] = mapped_column(Integer, default=0)
    best_breakdown: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    play_time_s: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class ReviewItem(Base):
    __tablename__ = "review_items"
    __table_args__ = (
        UniqueConstraint("user_id", "question_id", name="uq_review_user_question"),
        CheckConstraint("box BETWEEN 1 AND 3", name="ck_review_box"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"))
    question_id: Mapped[str] = mapped_column(String(64), ForeignKey("questions.id", ondelete="CASCADE"))
    box: Mapped[int] = mapped_column(Integer)
    last_seen_session: Mapped[int] = mapped_column(Integer)
    wrong_count: Mapped[int] = mapped_column(Integer)


class AnalyticsEvent(Base):
    __tablename__ = "analytics_events"
    __table_args__ = (
        Index("ix_analytics_name_created", "name", "created_at"),
        Index("ix_analytics_created", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    session_id: Mapped[str] = mapped_column(String(36))
    name: Mapped[str] = mapped_column(String(32))
    chapter_id: Mapped[str | None] = mapped_column(String(64), nullable=True)  # no FK: survives content edits
    payload: Mapped[dict] = mapped_column(JSON)
    client_ts: Mapped[datetime] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class ContentMeta(Base):
    __tablename__ = "content_meta"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text)
