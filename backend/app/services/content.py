"""Content read side: DB rows -> file-format dicts (§B6.3 M6), the cached API bundle, and the map loader."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.content.bundle import ORDER, build_bundle
from app.models import (
    Chapter,
    Character,
    ContentMeta,
    Event,
    EventCharacter,
    EventSource,
    Location,
    LocationReveal,
    Question,
    Source,
)

log = logging.getLogger("app.content")


@dataclass
class Content:
    """Whole content in the /data file format (children carry no chapter_id, questions carry position)."""

    sources: list = field(default_factory=list)
    characters: list = field(default_factory=list)
    chapters: list = field(default_factory=list)


def load_map(data_dir) -> dict:
    """Read DATA_DIR/map/vietnam_map.json (fatal at startup if missing or unparsable)."""
    path = Path(data_dir) / "map" / "vietnam_map.json"
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    if not isinstance(doc, dict):
        raise ValueError(f"{path}: phải là một object")
    return doc


# ------------------------------------------------------------------ row -> dict


def source_dict(s: Source) -> dict:
    return {
        "id": s.id, "kind": s.kind, "title": s.title, "author": s.author,
        "publisher": s.publisher, "year": s.year, "url": s.url, "note": s.note,
    }


def character_dict(c: Character) -> dict:
    return {
        "id": c.id, "name": c.name, "alt_names": list(c.alt_names or []), "title": c.title,
        "lifespan": c.lifespan, "bio": c.bio,
    }


def location_dict(loc: Location) -> dict:
    frag = dict(loc.fragment or {})
    return {
        "id": loc.id,
        "order": loc.order_index,
        "name": loc.name,
        "lon": loc.lon,
        "lat": loc.lat,
        "map_offset": [loc.offset_x, loc.offset_y],
        "description": loc.description,
        "unlock_requires": list(loc.unlock_requires or []),
        "npc": dict(loc.npc or {}),
        "dialogue": [dict(d) for d in loc.dialogue or []],
        "documents": json.loads(json.dumps(loc.documents or [])),
        "fragment": {"id": loc.fragment_id, "name": frag.get("name"), "description": frag.get("description")},
    }


def question_dict(q: Question) -> dict:
    return {
        "id": q.id,
        "location_id": q.location_id,
        "event_id": q.event_id,
        "type": q.type,
        "prompt": q.prompt,
        "options": list(q.options or []),
        "answer": list(q.answer) if isinstance(q.answer, list) else q.answer,
        "hint": q.hint,
        "explanation": q.explanation,
        "difficulty": q.difficulty,
        "position": q.position,
    }


def db_to_content_dicts(session: Session) -> Content:
    """The whole DB content as /data-format dicts; ordered lists come from their position columns."""
    sources = [source_dict(s) for s in session.scalars(select(Source).order_by(Source.id))]
    characters = [character_dict(c) for c in session.scalars(select(Character).order_by(Character.id))]

    reveals = {r.event_id: r.location_id for r in session.scalars(select(LocationReveal))}
    ev_sources: dict[str, list] = {}
    for es in session.scalars(select(EventSource).order_by(EventSource.event_id, EventSource.position)):
        ev_sources.setdefault(es.event_id, []).append({"source_id": es.source_id, "locator": es.locator})
    ev_chars: dict[str, list] = {}
    for ec in session.scalars(select(EventCharacter).order_by(EventCharacter.event_id, EventCharacter.position)):
        ev_chars.setdefault(ec.event_id, []).append(ec.character_id)

    locs: dict[str, list] = {}
    for loc in session.scalars(select(Location).order_by(Location.order_index, Location.id)):
        locs.setdefault(loc.chapter_id, []).append(location_dict(loc))
    events: dict[str, list] = {}
    for ev in session.scalars(select(Event).order_by(Event.sort_key, Event.id)):
        events.setdefault(ev.chapter_id, []).append(
            {
                "id": ev.id,
                "revealed_by_location_id": reveals.get(ev.id),
                "location_id": ev.location_id,
                "year": ev.year,
                "sort_key": ev.sort_key,
                "date_label": ev.date_label,
                "title": ev.title,
                "summary": ev.summary,
                "character_ids": ev_chars.get(ev.id, []),
                "in_timeline": ev.in_timeline,
                "sources": ev_sources.get(ev.id, []),
                "source_note": ev.source_note,
                "verified": ev.verified,
            }
        )
    questions: dict[str, list] = {}
    for q in session.scalars(select(Question).order_by(Question.position, Question.id)):
        questions.setdefault(q.chapter_id, []).append(question_dict(q))

    chapters = [
        {
            "id": ch.id,
            "order": ch.order_index,
            "title": ch.title,
            "subtitle": ch.subtitle,
            "period_label": ch.period_label,
            "start_year": ch.start_year,
            "end_year": ch.end_year,
            "intro": ch.intro,
            "locations": locs.get(ch.id, []),
            "events": events.get(ch.id, []),
            "questions": questions.get(ch.id, []),
        }
        for ch in session.scalars(select(Chapter).order_by(Chapter.order_index, Chapter.id))
    ]
    return Content(sources=sources, characters=characters, chapters=chapters)


# ------------------------------------------------------------------ meta + bundle


def get_meta(session: Session, key: str) -> str | None:
    row = session.get(ContentMeta, key)
    return row.value if row else None


def set_meta(session: Session, key: str, value: str) -> None:
    row = session.get(ContentMeta, key)
    if row is None:
        session.add(ContentMeta(key=key, value=value))
    else:
        row.value = value


def bundle_bytes(bundle: dict) -> bytes:
    """Same serialization as data/build_bundle.py, so the API body equals the committed file."""
    return json.dumps(bundle, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


class BundleCache:
    """Per-app cache of the built bundle, keyed by content_meta.content_version."""

    def __init__(self) -> None:
        self.version: str | None = None
        self.bundle: dict | None = None
        self.body: bytes | None = None

    def get(self, session: Session) -> dict:
        version = get_meta(session, "content_version")
        if version is not None and version == self.version and self.bundle is not None:
            return self.bundle
        content = db_to_content_dicts(session)
        bundle = build_bundle(content.chapters, content.sources, content.characters)
        if version is not None and version != bundle["content_version"]:
            log.warning("content_meta.content_version %s != built %s", version, bundle["content_version"])
        self.version, self.bundle, self.body = version, bundle, bundle_bytes(bundle)
        return bundle

    def get_body(self, session: Session) -> tuple[bytes, str]:
        bundle = self.get(session)
        return self.body, bundle["content_version"]


def event_out(ev: dict, chapter_id: str) -> dict:
    """File-format event -> API Event (bundle key order)."""
    d = {**ev, "chapter_id": chapter_id}
    return {k: d[k] for k in ORDER["event"]}


def question_out(q: dict, chapter_id: str, with_position: bool = False) -> dict:
    d = {**q, "chapter_id": chapter_id}
    out = {k: d[k] for k in ORDER["question"]}
    if with_position:
        out["position"] = q["position"]
    return out


@dataclass
class ChapterInfo:
    """What progress merging needs to know about a chapter."""

    id: str
    location_ids: list
    fragment_ids: list
    question_ids: set
    timeline_event_ids: set
    scored_questions: int
    max_score: int
    scored_question_ids: list = field(default_factory=list)   # questions of a location (they score points)
    sort_keys: dict = field(default_factory=dict)             # event id -> sort_key (timeline points)


def chapter_infos(session: Session, cache: BundleCache) -> dict[str, ChapterInfo]:
    bundle = cache.get(session)
    out = {}
    for ch in bundle["chapters"]:
        out[ch["id"]] = ChapterInfo(
            id=ch["id"],
            location_ids=[loc["id"] for loc in ch["locations"]],
            fragment_ids=[loc["fragment"]["id"] for loc in ch["locations"]],
            question_ids={q["id"] for q in ch["questions"]},
            timeline_event_ids=set(ch["timeline_event_ids"]),
            scored_questions=ch["question_count"],
            max_score=ch["max_score"],
            scored_question_ids=[q["id"] for q in ch["questions"] if q["location_id"] is not None],
            sort_keys={ev["id"]: ev["sort_key"] for ev in ch["events"]},
        )
    return out
