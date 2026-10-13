"""Content output shapes (§B6.0). The API emits the dicts built by app/content/bundle.py; these models
document the shapes (OpenAPI) and are used where a typed response helps."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class SourceRef(BaseModel):
    source_id: str
    locator: str


class Source(BaseModel):
    id: str
    kind: Literal["primary", "scholarly", "textbook", "web"]
    title: str
    author: str
    publisher: str | None
    year: int | None
    url: str | None
    note: str | None


class Character(BaseModel):
    id: str
    name: str
    alt_names: list[str]
    title: str
    lifespan: str | None
    bio: str


class Event(BaseModel):
    id: str
    chapter_id: str
    revealed_by_location_id: str
    location_id: str | None
    year: int
    sort_key: int
    date_label: str
    title: str
    summary: str
    character_ids: list[str]
    in_timeline: bool
    sources: list[SourceRef]
    source_note: str
    verified: bool


class Question(BaseModel):
    id: str
    chapter_id: str
    location_id: str | None
    event_id: str | None
    type: Literal["mcq", "order"]
    prompt: str
    options: list[str]
    answer: int | list[int]
    hint: str
    explanation: str
    difficulty: int


class ChapterSummary(BaseModel):
    id: str
    order: int
    title: str
    subtitle: str
    period_label: str
    start_year: int
    end_year: int
    location_count: int
    event_count: int
    question_count: int
    max_score: int


SUMMARY_KEYS = tuple(ChapterSummary.model_fields)
