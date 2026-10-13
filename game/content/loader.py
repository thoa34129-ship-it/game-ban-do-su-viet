"""Bundle (dict) -> dataclasses, NFC normalization, bundle check, N10 id filtering. Pure: no pygame."""

import json
import unicodedata
from dataclasses import dataclass

from content.models import (
    Chapter,
    Character,
    Content,
    DialogueLine,
    Document,
    Event,
    Fragment,
    Location,
    Npc,
    Question,
    Source,
    SourceRef,
)

SCHEMA_VERSION = 1

_REQUIRED = {
    "bundle": ("schema_version", "content_version", "chapters", "characters", "sources"),
    "chapter": (
        "id", "order", "title", "subtitle", "period_label", "start_year", "end_year", "location_count",
        "event_count", "question_count", "max_score", "intro", "locations", "events", "questions",
        "timeline_event_ids",
    ),
    "location": (
        "id", "chapter_id", "order", "name", "lon", "lat", "map_offset", "description", "unlock_requires",
        "reveals_event_ids", "question_ids", "npc", "dialogue", "documents", "fragment",
    ),
    "event": (
        "id", "chapter_id", "revealed_by_location_id", "location_id", "year", "sort_key", "date_label", "title",
        "summary", "character_ids", "in_timeline", "sources", "source_note", "verified",
    ),
    "question": (
        "id", "chapter_id", "location_id", "event_id", "type", "prompt", "options", "answer", "hint",
        "explanation", "difficulty",
    ),
}


def nfc(value):
    """Recursively NFC-normalize every string in a JSON-like value (returns new objects)."""
    if isinstance(value, str):
        return unicodedata.normalize("NFC", value)
    if isinstance(value, list):
        return [nfc(v) for v in value]
    if isinstance(value, dict):
        return {nfc(k): nfc(v) for k, v in value.items()}
    return value


def _has(d, kind):
    return isinstance(d, dict) and all(k in d for k in _REQUIRED[kind])


def check_bundle(data):
    """True if data looks like a usable bundle: schema_version 1, >=1 chapter, required keys present."""
    try:
        if not _has(data, "bundle") or data["schema_version"] != SCHEMA_VERSION:
            return False
        chapters = data["chapters"]
        if not isinstance(chapters, list) or not chapters:
            return False
        for ch in chapters:
            if not _has(ch, "chapter") or not ch["locations"]:
                return False
            if not all(_has(x, "location") for x in ch["locations"]):
                return False
            if not all(_has(x, "event") for x in ch["events"]):
                return False
            if not all(_has(x, "question") for x in ch["questions"]):
                return False
        return isinstance(data["characters"], list) and isinstance(data["sources"], list)
    except (TypeError, KeyError, AttributeError):
        return False


def _refs(items):
    return tuple(SourceRef(r["source_id"], r["locator"]) for r in items)


def _npc(d):
    """Npc with its optional `appearance` (string values only; the portrait renderer checks the values)."""
    look = d.get("appearance")
    pairs = ()
    if isinstance(look, dict):
        pairs = tuple(sorted((str(k), v) for k, v in look.items() if isinstance(v, str)))
    return Npc(d["name"], d["title"], pairs)


def _location(d):
    return Location(
        id=d["id"],
        chapter_id=d["chapter_id"],
        order=int(d["order"]),
        name=d["name"],
        lon=float(d["lon"]),
        lat=float(d["lat"]),
        map_offset=(int(d["map_offset"][0]), int(d["map_offset"][1])),
        description=d["description"],
        unlock_requires=tuple(d["unlock_requires"]),
        reveals_event_ids=tuple(d["reveals_event_ids"]),
        question_ids=tuple(d["question_ids"]),
        npc=_npc(d["npc"]),
        dialogue=tuple(DialogueLine(x["speaker"], x["text"]) for x in d["dialogue"]),
        documents=tuple(Document(x["title"], x["body"], _refs(x["source_refs"])) for x in d["documents"]),
        fragment=Fragment(d["fragment"]["id"], d["fragment"]["name"], d["fragment"]["description"]),
    )


def _event(d):
    return Event(
        id=d["id"],
        chapter_id=d["chapter_id"],
        revealed_by_location_id=d["revealed_by_location_id"],
        location_id=d["location_id"],
        year=int(d["year"]),
        sort_key=int(d["sort_key"]),
        date_label=d["date_label"],
        title=d["title"],
        summary=d["summary"],
        character_ids=tuple(d["character_ids"]),
        in_timeline=bool(d["in_timeline"]),
        sources=_refs(d["sources"]),
        source_note=d["source_note"],
        verified=bool(d["verified"]),
    )


def _question(d):
    answer = d["answer"]
    return Question(
        id=d["id"],
        chapter_id=d["chapter_id"],
        location_id=d["location_id"],
        event_id=d["event_id"],
        type=d["type"],
        prompt=d["prompt"],
        options=tuple(d["options"]),
        answer=tuple(answer) if isinstance(answer, list) else int(answer),
        hint=d["hint"],
        explanation=d["explanation"],
        difficulty=int(d["difficulty"]),
    )


def _chapter(d):
    return Chapter(
        id=d["id"],
        order=int(d["order"]),
        title=d["title"],
        subtitle=d["subtitle"],
        period_label=d["period_label"],
        start_year=int(d["start_year"]),
        end_year=int(d["end_year"]),
        location_count=int(d["location_count"]),
        event_count=int(d["event_count"]),
        question_count=int(d["question_count"]),
        max_score=int(d["max_score"]),
        intro=d["intro"],
        locations=sorted((_location(x) for x in d["locations"]), key=lambda loc: loc.order),
        events=[_event(x) for x in d["events"]],
        questions=[_question(x) for x in d["questions"]],
        timeline_event_ids=list(d["timeline_event_ids"]),
    )


def load_bundle(data):
    """Convert a bundle dict (already checked with check_bundle) into a Content object (NFC strings)."""
    data = nfc(data)
    return Content(
        schema_version=int(data["schema_version"]),
        content_version=str(data["content_version"]),
        chapters=[_chapter(c) for c in data["chapters"]],
        characters={
            c["id"]: Character(c["id"], c["name"], tuple(c["alt_names"]), c["title"], c["lifespan"], c["bio"])
            for c in data["characters"]
        },
        sources={
            s["id"]: Source(s["id"], s["kind"], s["title"], s["author"], s["publisher"], s["year"], s["url"], s["note"])
            for s in data["sources"]
        },
    )


def read_json(path):
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def load_bundled(path="assets/data/content_bundle.json"):
    data = read_json(path)
    if not check_bundle(data):
        raise ValueError("bundled content is invalid: " + str(path))
    return load_bundle(data)


def load_map(path="assets/data/vietnam_map.json"):
    return nfc(read_json(path))


# ---------------------------------------------------------------- N10: filter stored ids to the active bundle


@dataclass(frozen=True)
class ActiveIds:
    location_ids: frozenset
    fragment_ids: frozenset
    question_ids: frozenset
    timeline_event_ids: frozenset


def active_ids(chapter):
    return ActiveIds(
        location_ids=frozenset(chapter.location_ids),
        fragment_ids=frozenset(chapter.fragment_ids),
        question_ids=frozenset(chapter.question_ids),
        timeline_event_ids=frozenset(chapter.timeline_event_ids),
    )


def filter_ids(ids, allowed):
    """Ids present in `allowed`, first occurrence order kept. Returns a new list; input untouched."""
    out, seen = [], set()
    for x in ids or ():
        if x in allowed and x not in seen:
            seen.add(x)
            out.append(x)
    return out


def filter_answers(answers, allowed):
    return {k: dict(v) for k, v in (answers or {}).items() if k in allowed}


def filter_timeline(order, timeline_ids):
    """The stored order if it is a full permutation of the active timeline set, else None."""
    if order is None:
        return None
    if len(order) == len(timeline_ids) and set(order) == set(timeline_ids) and len(set(order)) == len(order):
        return list(order)
    return None


def filter_review(state, question_ids):
    state = state or {}
    return {
        "session": int(state.get("session", 0) or 0),
        "items": [dict(it) for it in state.get("items", []) if it.get("question_id") in question_ids],
    }
