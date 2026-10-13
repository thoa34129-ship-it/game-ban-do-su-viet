"""Location and chapter unlock rules. Pure.

Location states read the current run; chapter availability reads `record` (§B8 read rules).

ATTEMPTED ("Chưa đủ chứng cứ") is an available location whose quest was played to the end at least once
without answering every question correctly: the fragment was not awarded, the location can be played again."""

LOCKED = "locked"
AVAILABLE = "available"
ATTEMPTED = "attempted"
COMPLETED = "completed"
PLAYABLE = (AVAILABLE, ATTEMPTED)


def missing_requirements(location, completed_ids):
    done = set(completed_ids or ())
    return [r for r in location.unlock_requires if r not in done]


def location_state(location, completed_ids, attempted_ids=()):
    done = set(completed_ids or ())
    if location.id in done:
        return COMPLETED
    if missing_requirements(location, done):
        return LOCKED
    return ATTEMPTED if location.id in set(attempted_ids or ()) else AVAILABLE


def location_states(chapter, completed_ids, attempted_ids=()):
    return {loc.id: location_state(loc, completed_ids, attempted_ids) for loc in chapter.locations}


def first_available(chapter, completed_ids, attempted_ids=()):
    states = location_states(chapter, completed_ids, attempted_ids)
    for loc in chapter.locations:
        if states[loc.id] in PLAYABLE:
            return loc
    return chapter.locations[0] if chapter.locations else None


def remaining_locations(chapter, completed_ids):
    done = set(completed_ids or ())
    return [loc.id for loc in chapter.locations if loc.id not in done]


def timeline_available(chapter, completed_ids):
    return not remaining_locations(chapter, completed_ids)


def location_passed(answers, question_ids):
    """Rule "phải đủ chứng cứ": the fragment is awarded only when every question of the location ended correct
    (on the 1st or 2nd attempt). `answers` maps question_id -> {"correct", ...} of the attempt just played."""
    return all(bool((answers or {}).get(qid, {}).get("correct")) for qid in question_ids)


def unlocked_chapters(chapters, records):
    """Chapter ids available to play: the first chapter (by order) always; chapter N+1 once chapter N's
    record is completed. `records` maps chapter_id -> record dict (or None)."""
    out = []
    ordered = sorted(chapters, key=lambda c: c.order)
    for i, ch in enumerate(ordered):
        if i == 0:
            out.append(ch.id)
            continue
        prev = (records or {}).get(ordered[i - 1].id)
        if prev and prev.get("completed"):
            out.append(ch.id)
        else:
            break
    return out
