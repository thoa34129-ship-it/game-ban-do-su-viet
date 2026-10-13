"""Analytics batch input (§B6.6, N8)."""

from __future__ import annotations

import json
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, field_validator

from app.schemas.common import Id, StrictModel

EVENT_NAMES = (
    "session_start",
    "chapter_start",
    "location_complete",
    "question_answer",
    "hint_used",
    "timeline_submit",
    "chapter_complete",
    "review_session",
    "offline_mode",
)
MAX_PAYLOAD_BYTES = 2048
MAX_TS_MS = 4102444800000  # 2100-01-01T00:00:00Z
UUID_PATTERN = r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"


class AnalyticsEventIn(StrictModel):
    name: Literal[EVENT_NAMES]  # type: ignore[valid-type]
    ts: Annotated[int, Field(ge=0, le=MAX_TS_MS)]
    chapter_id: Id | None = None
    payload: dict = Field(default_factory=dict)

    @field_validator("payload")
    @classmethod
    def _payload_size(cls, v: dict) -> dict:
        size = len(json.dumps(v, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
        if size > MAX_PAYLOAD_BYTES:
            raise ValueError(f"payload tối đa {MAX_PAYLOAD_BYTES} byte (hiện {size})")
        return v


class AnalyticsBatchIn(StrictModel):
    session_id: Annotated[str, StringConstraints(pattern=UUID_PATTERN)]
    events: Annotated[list[AnalyticsEventIn], Field(min_length=1, max_length=50)]
