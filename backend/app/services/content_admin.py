"""Content write side (§B6.7, §B10): admin CRUD, import, and re-applying /data.

Every write goes through the same steps: load the whole DB content as dicts, apply the change in memory,
validate the full merged content, and only then write the difference in the §B6.7 order (deletes children
before parents, upserts parents before children). Rows are updated in place, never deleted-and-reinserted,
so FK cascades from progress/review_items fire only for content that was really removed. JSON columns
always get new objects (N12).
"""

from __future__ import annotations

import copy
import logging
from collections.abc import Callable

from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.content.bundle import build_bundle
from app.content.validation import validate_content
from app.db import iso_z, utcnow
from app.errors import AppError
from app.models import (
    Chapter,
    Character,
    Event,
    EventCharacter,
    EventSource,
    Location,
    LocationReveal,
    Progress,
    Question,
    Source,
)
from app.services.content import Content, db_to_content_dicts, set_meta

log = logging.getLogger("app.content_admin")

KINDS = ("chapters", "locations", "events", "questions", "sources", "characters")


def _counts() -> dict:
    return {
        "created": {k: 0 for k in KINDS},
        "updated": {k: 0 for k in KINDS},
        "deleted": {k: 0 for k in KINDS},
    }


def _index(content: Content) -> dict:
    """kind -> {id: (chapter_id | None, dict)}"""
    idx = {k: {} for k in KINDS}
    for s in content.sources:
        idx["sources"][s["id"]] = (None, s)
    for c in content.characters:
        idx["characters"][c["id"]] = (None, c)
    for ch in content.chapters:
        head = {k: v for k, v in ch.items() if k not in ("locations", "events", "questions")}
        idx["chapters"][ch["id"]] = (None, head)
        for kind in ("locations", "events", "questions"):
            for item in ch.get(kind) or []:
                idx[kind][item["id"]] = (ch["id"], item)
    return idx


def issues_payload(issues) -> list[dict]:
    return [{"level": i.level, "path": i.path, "message": i.message} for i in issues]


def check_valid(content: Content, map_geo: dict, mode: str = "admin") -> list:
    """Raise 422 content_invalid if the merged content has errors; return the warnings."""
    issues = validate_content(content.sources, content.characters, content.chapters, map_geo, mode=mode)
    errors = [i for i in issues if i.level == "error"]
    if errors:
        log.info("admin.content_rejected count=%d", len(errors))
        raise AppError(
            422,
            "content_invalid",
            "Nội dung không hợp lệ.",
            {"issues": issues_payload(errors)},
        )
    return [i for i in issues if i.level != "error"]


# ------------------------------------------------------------------ writers (one per kind)


def _write_source(session: Session, s: dict) -> None:
    row = session.get(Source, s["id"]) or Source(id=s["id"])
    row.kind, row.title, row.author = s["kind"], s["title"], s["author"]
    row.publisher, row.year, row.url, row.note = s["publisher"], s["year"], s["url"], s["note"]
    session.add(row)


def _write_character(session: Session, c: dict) -> None:
    row = session.get(Character, c["id"]) or Character(id=c["id"])
    row.name, row.title, row.lifespan, row.bio = c["name"], c["title"], c["lifespan"], c["bio"]
    row.alt_names = list(c["alt_names"])
    session.add(row)


def _write_chapter(session: Session, ch: dict) -> None:
    row = session.get(Chapter, ch["id"]) or Chapter(id=ch["id"])
    row.order_index = ch["order"]
    row.title, row.subtitle, row.period_label = ch["title"], ch["subtitle"], ch["period_label"]
    row.start_year, row.end_year, row.intro = ch["start_year"], ch["end_year"], ch["intro"]
    session.add(row)


def _write_location(session: Session, cid: str, loc: dict) -> None:
    row = session.get(Location, loc["id"]) or Location(id=loc["id"])
    row.chapter_id = cid
    row.order_index = loc["order"]
    row.name, row.description = loc["name"], loc["description"]
    row.lon, row.lat = float(loc["lon"]), float(loc["lat"])
    row.offset_x, row.offset_y = int(loc["map_offset"][0]), int(loc["map_offset"][1])
    row.unlock_requires = list(loc["unlock_requires"])
    row.npc = copy.deepcopy(loc["npc"])
    row.dialogue = copy.deepcopy(loc["dialogue"])
    row.documents = copy.deepcopy(loc["documents"])
    frag = loc["fragment"]
    row.fragment_id = frag["id"]
    row.fragment = {"name": frag["name"], "description": frag["description"]}
    session.add(row)


def _write_event(session: Session, cid: str, ev: dict) -> None:
    row = session.get(Event, ev["id"]) or Event(id=ev["id"])
    row.chapter_id = cid
    row.location_id = ev["location_id"]
    row.year, row.sort_key = ev["year"], ev["sort_key"]
    row.date_label, row.title, row.summary = ev["date_label"], ev["title"], ev["summary"]
    row.in_timeline, row.source_note, row.verified = ev["in_timeline"], ev["source_note"], ev["verified"]
    session.add(row)
    session.flush()
    eid = ev["id"]
    session.execute(delete(LocationReveal).where(LocationReveal.event_id == eid))
    session.execute(delete(EventSource).where(EventSource.event_id == eid))
    session.execute(delete(EventCharacter).where(EventCharacter.event_id == eid))
    lid = ev["revealed_by_location_id"]
    used = session.scalars(select(LocationReveal.position).where(LocationReveal.location_id == lid)).all()
    session.add(LocationReveal(location_id=lid, event_id=eid, position=(max(used) + 1) if used else 0))
    for i, ref in enumerate(ev["sources"]):
        session.add(EventSource(event_id=eid, position=i, source_id=ref["source_id"], locator=ref["locator"]))
    for i, char_id in enumerate(ev["character_ids"]):
        session.add(EventCharacter(event_id=eid, position=i, character_id=char_id))


def _write_question(session: Session, cid: str, q: dict) -> None:
    row = session.get(Question, q["id"]) or Question(id=q["id"])
    row.chapter_id = cid
    row.location_id, row.event_id = q["location_id"], q["event_id"]
    row.type, row.prompt = q["type"], q["prompt"]
    row.options = list(q["options"])
    row.answer = list(q["answer"]) if isinstance(q["answer"], list) else q["answer"]
    row.hint, row.explanation = q["hint"], q["explanation"]
    row.difficulty, row.position = q["difficulty"], q["position"]
    session.add(row)


def _delete_event(session: Session, eid: str) -> None:
    session.execute(delete(LocationReveal).where(LocationReveal.event_id == eid))
    session.execute(delete(EventSource).where(EventSource.event_id == eid))
    session.execute(delete(EventCharacter).where(EventCharacter.event_id == eid))
    session.execute(delete(Event).where(Event.id == eid))


# ------------------------------------------------------------------ diff + write


def sync_to(session: Session, current: Content, target: Content, write: bool = True) -> dict:
    """Make the DB content equal `target`. Returns created/updated/deleted counts per kind. With
    write=False only the counts are computed (dry run)."""
    cur, tgt = _index(current), _index(target)
    counts = _counts()
    for kind in KINDS:
        for item_id, (cid, d) in tgt[kind].items():
            if item_id not in cur[kind]:
                counts["created"][kind] += 1
            elif cur[kind][item_id] != (cid, d):
                counts["updated"][kind] += 1
        counts["deleted"][kind] = sum(1 for i in cur[kind] if i not in tgt[kind])
    if not write:
        return counts
    # Rows loaded by db_to_content_dicts would conflict with the bulk deletes + re-inserts of child rows.
    session.expunge_all()

    def changed(kind: str, item_id: str) -> bool:
        return cur[kind].get(item_id) != tgt[kind][item_id]

    # 1. deletes, children before parents
    for qid in [i for i in cur["questions"] if i not in tgt["questions"]]:
        session.execute(delete(Question).where(Question.id == qid))
    removed_events = [i for i in cur["events"] if i not in tgt["events"]]
    if removed_events:
        # A kept question may still point at a removed event (RESTRICT); its new value is written below.
        session.execute(
            update(Question).where(Question.event_id.in_(removed_events)).values(event_id=None)
        )
    for eid in removed_events:
        _delete_event(session, eid)
    for lid in [i for i in cur["locations"] if i not in tgt["locations"]]:
        session.execute(delete(Location).where(Location.id == lid))
    for cid in [i for i in cur["chapters"] if i not in tgt["chapters"]]:
        session.execute(delete(Chapter).where(Chapter.id == cid))
    session.flush()

    # 2. upserts, parents before children
    for sid, (_, s) in tgt["sources"].items():
        if changed("sources", sid):
            _write_source(session, s)
    for char_id, (_, c) in tgt["characters"].items():
        if changed("characters", char_id):
            _write_character(session, c)
    session.flush()
    for cid, (_, ch) in tgt["chapters"].items():
        if changed("chapters", cid):
            _write_chapter(session, ch)
    session.flush()
    for lid, (cid, loc) in tgt["locations"].items():
        if changed("locations", lid):
            _write_location(session, cid, loc)
    session.flush()
    for eid, (cid, ev) in tgt["events"].items():
        if changed("events", eid):
            _write_event(session, cid, ev)
    session.flush()
    for qid, (cid, q) in tgt["questions"].items():
        if changed("questions", qid):
            _write_question(session, cid, q)
    session.flush()

    # 3. globals absent from the target (only /data re-application removes them; admin targets keep all)
    for sid in [i for i in cur["sources"] if i not in tgt["sources"]]:
        session.execute(delete(Source).where(Source.id == sid))
    for char_id in [i for i in cur["characters"] if i not in tgt["characters"]]:
        session.execute(delete(Character).where(Character.id == char_id))
    session.flush()
    return counts


def _store_version(session: Session, target: Content) -> str:
    version = build_bundle(target.chapters, target.sources, target.characters)["content_version"]
    set_meta(session, "schema_version", "1")
    set_meta(session, "content_version", version)
    return version


def apply_change(
    session: Session, map_geo: dict, mutate: Callable[[Content], None], dry_run: bool = False
) -> tuple[dict, list, Content]:
    """Load -> mutate in memory -> validate (mode='admin') -> write the difference -> new content_version.

    `mutate` edits the Content in place and may raise AppError (404/409/422) before validation.
    Returns (counts, warnings, target)."""
    current = db_to_content_dicts(session)
    target = copy.deepcopy(current)
    mutate(target)
    warnings = check_valid(target, map_geo, mode="admin")
    if dry_run:
        return sync_to(session, current, target, write=False), warnings, target
    try:
        counts = sync_to(session, current, target)
        _store_version(session, target)
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        log.info("admin.content_conflict %s", exc.orig)
        raise AppError(409, "content_conflict", "Xung đột dữ liệu khi ghi nội dung, vui lòng thử lại.") from exc
    except Exception:
        session.rollback()
        raise
    return counts, warnings, target


# ------------------------------------------------------------------ helpers used by the admin routes


def find_chapter(content: Content, chapter_id: str) -> dict | None:
    return next((ch for ch in content.chapters if ch["id"] == chapter_id), None)


def find_child(content: Content, kind: str, item_id: str) -> tuple[dict, dict] | tuple[None, None]:
    for ch in content.chapters:
        for item in ch[kind]:
            if item["id"] == item_id:
                return ch, item
    return None, None


def import_mutation(chapter: dict, sources: list, characters: list) -> Callable[[Content], None]:
    """Import semantics (M7): upsert the chapter by id and replace its child set; upsert globals only."""

    def mutate(content: Content) -> None:
        by_id = {s["id"]: s for s in content.sources}
        for s in sources:
            by_id[s["id"]] = copy.deepcopy(s)
        content.sources = sorted(by_id.values(), key=lambda s: s["id"])
        by_id = {c["id"]: c for c in content.characters}
        for c in characters:
            by_id[c["id"]] = copy.deepcopy(c)
        content.characters = sorted(by_id.values(), key=lambda c: c["id"])
        new = copy.deepcopy(chapter)
        for i, ch in enumerate(content.chapters):
            if ch["id"] == new["id"]:
                content.chapters[i] = new
                break
        else:
            content.chapters.append(new)

    return mutate


# ------------------------------------------------------------------ /data re-application (§B10, AC 24)


def apply_data_dir(session: Session, data: Content) -> dict:
    """Upsert /data content in place (caller has validated it with mode='cli'), delete only removed ids,
    then prune progress ids that no longer exist (second transaction)."""
    current = db_to_content_dicts(session)
    try:
        counts = sync_to(session, current, data)
        version = _store_version(session, data)
        set_meta(session, "data_hash", version)
        set_meta(session, "seeded_at", iso_z(utcnow()))
        session.commit()
    except Exception:
        session.rollback()
        raise
    prune_progress(session, data)
    return counts


def prune_progress(session: Session, content: Content) -> int:
    """Drop completed_locations/fragments/answers entries whose ids no longer exist. Returns rows changed."""
    by_chapter = {}
    for ch in content.chapters:
        by_chapter[ch["id"]] = (
            {loc["id"] for loc in ch["locations"]},
            {loc["fragment"]["id"] for loc in ch["locations"]},
            {q["id"] for q in ch["questions"]},
        )
    changed = 0
    for row in session.scalars(select(Progress)):
        locs, frags, qids = by_chapter.get(row.chapter_id, (set(), set(), set()))
        new_locs = sorted(x for x in row.completed_locations or [] if x in locs)
        new_frags = sorted(x for x in row.fragments or [] if x in frags)
        new_answers = {k: dict(v) for k, v in (row.answers or {}).items() if k in qids}
        if (
            new_locs != sorted(row.completed_locations or [])
            or new_frags != sorted(row.fragments or [])
            or new_answers.keys() != (row.answers or {}).keys()
        ):
            row.completed_locations, row.fragments, row.answers = new_locs, new_frags, new_answers
            changed += 1
    if changed:
        session.commit()
        log.info("progress.pruned rows=%d", changed)
    return changed
