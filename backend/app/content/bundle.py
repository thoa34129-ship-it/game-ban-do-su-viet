"""Single content bundle builder (§B6.3, plan.md §3 N11).

Pure function, stdlib only. Used by the API (`services/content.py`) and by `data/build_bundle.py`, so the
API bundle and game/assets/data/content_bundle.json are byte-identical for the same content.
"""

from __future__ import annotations

import copy
import hashlib
import json

SCHEMA_VERSION = 1

# Output key order of every emitted entity (§B6.0 shapes). KEYS holds the same sets for the check.
ORDER: dict[str, tuple[str, ...]] = {
    "chapter": (
        "id", "order", "title", "subtitle", "period_label", "start_year", "end_year",
        "location_count", "event_count", "question_count", "max_score",
        "intro", "locations", "events", "questions", "timeline_event_ids",
    ),
    "location": (
        "id", "chapter_id", "order", "name", "lon", "lat", "map_offset", "description",
        "unlock_requires", "reveals_event_ids", "question_ids", "npc", "dialogue", "documents", "fragment",
    ),
    "event": (
        "id", "chapter_id", "revealed_by_location_id", "location_id", "year", "sort_key", "date_label",
        "title", "summary", "character_ids", "in_timeline", "sources", "source_note", "verified",
    ),
    "question": (
        "id", "chapter_id", "location_id", "event_id", "type", "prompt", "options", "answer",
        "hint", "explanation", "difficulty",
    ),
    "source": ("id", "kind", "title", "author", "publisher", "year", "url", "note"),
    "character": ("id", "name", "alt_names", "title", "lifespan", "bio"),
}
KEYS: dict[str, frozenset] = {kind: frozenset(keys) for kind, keys in ORDER.items()}

SCORE_PER_QUESTION = 100
SCORE_BONUS = 500  # timeline 300 + speed 200 (§B11.2)


def _emit(kind: str, d: dict) -> dict:
    keys = set(d)
    if keys != KEYS[kind]:
        missing = sorted(KEYS[kind] - keys)
        extra = sorted(keys - KEYS[kind])
        raise ValueError(f"bundle keys mismatch: {kind} {d.get('id')}: missing={missing} extra={extra}")
    return {k: d[k] for k in ORDER[kind]}


def _event_key(ev: dict):
    return (ev["sort_key"], ev["id"])


def build_bundle(chapters: list[dict], sources: list[dict], characters: list[dict]) -> dict:
    out_chapters = []
    for raw in sorted(copy.deepcopy(chapters), key=lambda c: c["order"]):
        cid = raw["id"]
        locations = sorted(raw.pop("locations"), key=lambda x: (x["order"], x["id"]))
        events = sorted(raw.pop("events"), key=_event_key)
        questions = raw.pop("questions")
        loc_order = {loc["id"]: loc["order"] for loc in locations}

        questions.sort(
            key=lambda q: (loc_order.get(q["location_id"], 9999), q["position"], q["id"])
        )
        out_locations = []
        for loc in locations:
            loc["chapter_id"] = cid
            loc["lon"] = float(loc["lon"])
            loc["lat"] = float(loc["lat"])
            loc["reveals_event_ids"] = [e["id"] for e in events if e["revealed_by_location_id"] == loc["id"]]
            loc["question_ids"] = [
                q["id"]
                for q in sorted(
                    (q for q in questions if q["location_id"] == loc["id"]),
                    key=lambda q: (q["position"], q["id"]),
                )
            ]
            out_locations.append(_emit("location", loc))

        out_events = []
        for ev in events:
            ev["chapter_id"] = cid
            out_events.append(_emit("event", ev))

        out_questions = []
        for q in questions:
            q["chapter_id"] = cid
            q.pop("position")
            out_questions.append(_emit("question", q))

        scored = sum(1 for q in out_questions if q["location_id"] is not None)
        raw["locations"] = out_locations
        raw["events"] = out_events
        raw["questions"] = out_questions
        raw["timeline_event_ids"] = [e["id"] for e in out_events if e["in_timeline"]]
        raw["location_count"] = len(out_locations)
        raw["event_count"] = len(out_events)
        raw["question_count"] = scored
        raw["max_score"] = SCORE_PER_QUESTION * scored + SCORE_BONUS
        out_chapters.append(_emit("chapter", raw))

    bundle = {
        "schema_version": SCHEMA_VERSION,
        "content_version": "",
        "chapters": out_chapters,
        "characters": [_emit("character", c) for c in sorted(copy.deepcopy(characters), key=lambda c: c["id"])],
        "sources": [_emit("source", s) for s in sorted(copy.deepcopy(sources), key=lambda s: s["id"])],
    }
    canonical = json.dumps(
        {k: v for k, v in bundle.items() if k != "content_version"},
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    bundle["content_version"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]
    return bundle
