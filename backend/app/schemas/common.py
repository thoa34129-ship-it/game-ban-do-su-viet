"""Shared Pydantic building blocks (§B7)."""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.content import limits

Id = Annotated[str, StringConstraints(pattern=limits.ID_PATTERN)]


class StrictModel(BaseModel):
    """extra="forbid" + stripped strings for every input model (§B7)."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


def text(key: str):
    """Annotated str with the min/max length of limits.TEXT[key] (M1)."""
    lo, hi = limits.TEXT[key]
    return Annotated[str, StringConstraints(min_length=lo, max_length=hi)]


class ErrorInfo(BaseModel):
    code: str
    message: str
    details: object | None = None


class ErrorOut(BaseModel):
    error: ErrorInfo
