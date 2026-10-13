"""Admin input models (§B6.7). No defaults anywhere (a missing key is 422), limits from limits.py (M1).

Structural bounds here are for UX only; the owner of every content rule is app/content/validation.py,
which runs on the full merged content (422 content_invalid)."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field, model_validator

from app.content import limits
from app.schemas.common import Id, StrictModel, text

_YEAR = limits.RANGES["year"]
_POS = limits.RANGES["position"]
_DIFF = limits.RANGES["difficulty"]

Year = Annotated[int, Field(ge=int(_YEAR[0]), le=int(_YEAR[1]))]
SortKey = Annotated[int, Field(ge=int(_YEAR[0]) * 100 - 99, le=int(_YEAR[1]) * 100 + 99)]
OptionStr = text("question.option")


class SourceRefIn(StrictModel):
    source_id: Id
    locator: text("source_ref.locator")  # type: ignore[valid-type]


class EventIn(StrictModel):
    id: Id
    chapter_id: Id
    revealed_by_location_id: Id
    location_id: Id | None
    year: Year
    sort_key: SortKey
    date_label: text("event.date_label")  # type: ignore[valid-type]
    title: text("event.title")  # type: ignore[valid-type]
    summary: text("event.summary")  # type: ignore[valid-type]
    character_ids: Annotated[list[Id], Field(max_length=limits.LISTS["event.character_ids"][1])]
    in_timeline: bool
    # No min_length (M7): the >=2 non-web rule has one owner, validation.py (E-SOURCES -> content_invalid).
    sources: Annotated[list[SourceRefIn], Field(max_length=limits.LISTS["event.sources"][1])]
    source_note: text("event.source_note")  # type: ignore[valid-type]
    verified: bool

    def to_file_dict(self) -> dict:
        d = self.model_dump()
        d.pop("chapter_id")
        return d


class QuestionIn(StrictModel):
    id: Id
    chapter_id: Id
    location_id: Id | None
    event_id: Id | None
    type: Literal["mcq", "order"]
    prompt: text("question.prompt")  # type: ignore[valid-type]
    # 3..5 for UX only (M6); mcq == 4 is enforced by E-QUESTION.
    options: Annotated[list[OptionStr], Field(min_length=3, max_length=5)]  # type: ignore[valid-type]
    answer: int | list[int]
    hint: text("question.hint")  # type: ignore[valid-type]
    explanation: text("question.explanation")  # type: ignore[valid-type]
    difficulty: Annotated[int, Field(ge=int(_DIFF[0]), le=int(_DIFF[1]))]
    position: Annotated[int, Field(ge=int(_POS[0]), le=int(_POS[1]))]

    def to_file_dict(self) -> dict:
        d = self.model_dump()
        d.pop("chapter_id")
        return d


class ImportFile(StrictModel):
    """Structure is checked against the shared JSON Schema ($defs/importFile) in the route."""

    schema_version: Literal[1]
    chapter: dict
    sources: list[dict]  # required, may be [] (N6)
    characters: list[dict]  # required, may be [] (N6)


class UserPatch(StrictModel):
    role: Literal["player", "admin"] | None = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def _at_least_one(self) -> "UserPatch":
        if self.role is None and self.is_active is None:
            raise ValueError("cần ít nhất một trường: role hoặc is_active")
        return self
