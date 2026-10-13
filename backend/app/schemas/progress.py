"""Progress input models (§B6.4, bounds §B7)."""

from __future__ import annotations

from typing import Annotated

from pydantic import Field, field_validator

from app.schemas.common import Id, StrictModel

MAX_IDS = 200
BigInt = Annotated[int, Field(ge=-1_000_000_000, le=1_000_000_000)]


class AnswerIn(StrictModel):
    correct: bool
    attempts: Annotated[int, Field(ge=0, le=10)]
    hint_used: bool


class BreakdownIn(StrictModel):
    questions: BigInt
    timeline: BigInt
    speed: BigInt


class RunIn(StrictModel):
    score: BigInt
    breakdown: BreakdownIn


class ChapterProgressIn(StrictModel):
    completed_locations: Annotated[list[Id], Field(max_length=MAX_IDS)]
    fragments: Annotated[list[Id], Field(max_length=MAX_IDS)]
    answers: dict[Id, AnswerIn]
    timeline_order: Annotated[list[Id], Field(max_length=MAX_IDS)] | None
    completed: bool
    run: RunIn | None
    play_time_s: BigInt

    @field_validator("answers")
    @classmethod
    def _answers_size(cls, v: dict) -> dict:
        if len(v) > MAX_IDS:
            raise ValueError(f"answers tối đa {MAX_IDS} câu")
        return v


class ReviewItemIn(StrictModel):
    question_id: Id
    box: Annotated[int, Field(ge=1, le=3)]
    last_seen_session: Annotated[int, Field(ge=0, le=100_000)]
    wrong_count: Annotated[int, Field(ge=0, le=1000)]


class ReviewStateIn(StrictModel):
    session: Annotated[int, Field(ge=0, le=100_000)]
    items: Annotated[list[ReviewItemIn], Field(max_length=500)]


class ImportGuestIn(StrictModel):
    chapters: dict[Id, ChapterProgressIn]
    review: ReviewStateIn

    @field_validator("chapters")
    @classmethod
    def _chapters_size(cls, v: dict) -> dict:
        if len(v) > 50:
            raise ValueError("tối đa 50 chương")
        return v
