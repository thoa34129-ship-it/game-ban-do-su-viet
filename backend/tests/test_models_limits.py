"""M1: every String(n) content column is at least as long as its limit in limits.py."""

from __future__ import annotations

from sqlalchemy import String, Text

from app.content import limits
from app.models import Base

# (table, column) -> limits.TEXT key. Text columns are unbounded and always pass.
COLUMN_LIMITS = {
    ("chapters", "title"): "chapter.title",
    ("chapters", "subtitle"): "chapter.subtitle",
    ("chapters", "period_label"): "chapter.period_label",
    ("chapters", "intro"): "chapter.intro",
    ("locations", "name"): "location.name",
    ("locations", "description"): "location.description",
    ("events", "date_label"): "event.date_label",
    ("events", "title"): "event.title",
    ("events", "summary"): "event.summary",
    ("events", "source_note"): "event.source_note",
    ("event_sources", "locator"): "source_ref.locator",
    ("sources", "title"): "source.title",
    ("sources", "author"): "source.author",
    ("sources", "publisher"): "source.publisher",
    ("sources", "url"): "source.url",
    ("sources", "note"): "source.note",
    ("characters", "name"): "character.name",
    ("characters", "title"): "character.title",
    ("characters", "lifespan"): "character.lifespan",
    ("characters", "bio"): "character.bio",
    ("questions", "prompt"): "question.prompt",
    ("questions", "hint"): "question.hint",
    ("questions", "explanation"): "question.explanation",
}
ID_COLUMNS = [
    ("chapters", "id"), ("locations", "id"), ("locations", "chapter_id"), ("locations", "fragment_id"),
    ("events", "id"), ("events", "location_id"), ("questions", "id"), ("questions", "event_id"),
    ("sources", "id"), ("characters", "id"), ("event_sources", "source_id"),
    ("event_characters", "character_id"), ("analytics_events", "chapter_id"),
]
ID_MAX = 64  # limits.ID_PATTERN = ^[a-z0-9_]{3,64}$


def _column(table: str, column: str):
    return Base.metadata.tables[table].c[column]


def test_limits_match_columns():
    for (table, column), key in COLUMN_LIMITS.items():
        col_type = _column(table, column).type
        if isinstance(col_type, Text):
            continue
        assert isinstance(col_type, String), (table, column)
        assert col_type.length >= limits.TEXT[key][1], f"{table}.{column} String({col_type.length}) < {key}"
    assert "{3,64}" in limits.ID_PATTERN
    for table, column in ID_COLUMNS:
        assert _column(table, column).type.length >= ID_MAX, (table, column)


def test_every_text_limit_is_mapped_or_json():
    # Keys stored inside JSON columns (npc, dialogue, documents, fragment, alt_names, options) have no column.
    json_keys = {
        "npc.name", "npc.title", "dialogue.speaker", "dialogue.text", "document.title", "document.body",
        "fragment.name", "fragment.description", "character.alt_name", "question.option",
    }
    assert set(limits.TEXT) == set(COLUMN_LIMITS.values()) | json_keys
