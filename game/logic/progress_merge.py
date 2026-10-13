"""Local progress merge (§B6.4 rules, H1). Pure; mirrors backend app/services/progress.py::merge_record.

payload_from_run(run, chapter) -> ChapterProgressIn   used only for the local merge at a trigger
record_to_in(record)           -> ChapterProgressIn   the ONLY sync payload builder (also guest import)
merge_chapter_local(record, payload, chapter) -> ChapterProgress (always new lists/dicts)
"""

from logic import scoring

MAX_PLAY_TIME_S = 604800


def empty_record(chapter_id):
    return {
        "chapter_id": chapter_id,
        "completed_locations": [],
        "fragments": [],
        "answers": {},
        "timeline_order": None,
        "completed": False,
        "best_score": 0,
        "stars": 0,
        "best_breakdown": None,
        "play_time_s": 0,
    }


def _answer(value):
    return {"correct": bool(value["correct"]), "attempts": int(value["attempts"]), "hint_used": bool(value["hint_used"])}


def merge_chapter_local(record, payload, chapter):
    rec = empty_record(chapter.id) if record is None else record
    loc_set = set(chapter.location_ids)
    frag_set = set(chapter.fragment_ids)
    qids = chapter.question_ids
    tl_ids = set(chapter.timeline_event_ids)

    incoming_locs = list(payload.get("completed_locations") or [])
    incoming_frags = list(payload.get("fragments") or [])
    incoming_answers = dict(payload.get("answers") or {})

    locations = sorted((set(rec.get("completed_locations") or []) & loc_set) | {x for x in incoming_locs if x in loc_set})
    fragments = sorted((set(rec.get("fragments") or []) & frag_set) | {x for x in incoming_frags if x in frag_set})
    answers = {k: dict(v) for k, v in (rec.get("answers") or {}).items()}
    for key, value in incoming_answers.items():
        if key in qids:
            answers[key] = _answer(value)

    timeline = list(rec["timeline_order"]) if rec.get("timeline_order") is not None else None
    incoming_tl = payload.get("timeline_order")
    if incoming_tl is not None:
        n = len(tl_ids)
        if len(incoming_tl) == n and len(set(incoming_tl)) == n and set(incoming_tl) == tl_ids:
            timeline = list(incoming_tl)

    all_done = loc_set.issubset(locations) and timeline is not None
    completed = bool(rec.get("completed")) or (bool(payload.get("completed")) and all_done)

    best_score = int(rec.get("best_score") or 0)
    best_breakdown = dict(rec["best_breakdown"]) if rec.get("best_breakdown") else None
    run = payload.get("run")
    if run is not None:
        clamped = scoring.clamp_breakdown(run["breakdown"], chapter.scored_questions)
        score = sum(clamped.values())
        if score > best_score:
            best_score, best_breakdown = score, clamped

    incoming_time = max(0, min(int(payload.get("play_time_s") or 0), MAX_PLAY_TIME_S))
    play_time = max(int(rec.get("play_time_s") or 0), incoming_time)
    return {
        "chapter_id": chapter.id,
        "completed_locations": locations,
        "fragments": fragments,
        "answers": answers,
        "timeline_order": timeline,
        "completed": completed,
        "best_score": best_score,
        "stars": scoring.stars(best_score, chapter.max_score),
        "best_breakdown": best_breakdown,
        "play_time_s": play_time,
    }


def payload_from_run(run, chapter):
    submitted = bool(run.get("submitted"))
    locs = list(run.get("completed_locations") or [])
    return {
        "completed_locations": locs,
        "fragments": list(run.get("fragments") or []),
        "answers": {k: _answer(v) for k, v in (run.get("answers") or {}).items()},
        "timeline_order": list(run["timeline_order"]) if run.get("timeline_order") is not None else None,
        "completed": submitted and set(locs) == set(chapter.location_ids),
        "run": _copy_result(run.get("result")) if submitted else None,
        "play_time_s": int(run.get("base_play_time_s") or 0) + int(run.get("active_time_s") or 0),
    }


def _copy_result(result):
    if not result:
        return None
    return {"score": int(result["score"]), "breakdown": dict(result["breakdown"])}


def record_to_in(record):
    bd = record.get("best_breakdown")
    return {
        "completed_locations": list(record.get("completed_locations") or []),
        "fragments": list(record.get("fragments") or []),
        "answers": {k: _answer(v) for k, v in (record.get("answers") or {}).items()},
        "timeline_order": list(record["timeline_order"]) if record.get("timeline_order") is not None else None,
        "completed": bool(record.get("completed")),
        "run": {"score": int(record.get("best_score") or 0), "breakdown": dict(bd)} if bd else None,
        "play_time_s": int(record.get("play_time_s") or 0),
    }
