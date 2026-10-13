"""Leitner review, session based (§B11.3). Pure; every function returns new objects.

state = {"session": int, "items": [{"question_id", "box": 1|2|3, "last_seen_session", "wrong_count"}]}
"""

GAP = {1: 0, 2: 2, 3: 4}
MAX_PER_SESSION = 10


def empty_state():
    return {"session": 0, "items": []}


def copy_state(state):
    state = state or empty_state()
    return {"session": int(state.get("session", 0)), "items": [dict(it) for it in state.get("items", [])]}


def is_due(item, session):
    return session - item["last_seen_session"] >= GAP[item["box"]]


def _sort_key(item):
    return (item["box"], -item["wrong_count"], item["question_id"])


def open_session(state, question_filter=None):
    """Return (new_session, due_items). Empty filtered queue -> (S unchanged, [])."""
    state = state or empty_state()
    s = int(state.get("session", 0))
    items = [dict(it) for it in state.get("items", []) if question_filter is None or question_filter(it["question_id"])]
    if not items:
        return s, []
    s_new = s + 1
    if not any(is_due(it, s_new) for it in items):
        s_new = min(it["last_seen_session"] + GAP[it["box"]] for it in items)
    due = sorted((it for it in items if is_due(it, s_new)), key=_sort_key)
    return s_new, due[:MAX_PER_SESSION]


def with_session(state, session):
    out = copy_state(state)
    out["session"] = int(session)
    return out


def answer_review(state, question_id, correct, session):
    """Apply one review answer at session S: correct -> box+1 (removed after box 3); wrong -> box 1."""
    out = copy_state(state)
    items = []
    for it in out["items"]:
        if it["question_id"] != question_id:
            items.append(it)
            continue
        it["last_seen_session"] = int(session)
        if correct:
            if it["box"] >= 3:
                continue  # removed from the queue
            it["box"] += 1
        else:
            it["box"] = 1
            it["wrong_count"] += 1
        items.append(it)
    out["items"] = items
    return out


def record_quest_wrong(state, question_id):
    """Wrong first attempt in a quest: upsert box=1, wrong_count+=1, last_seen_session=current S."""
    out = copy_state(state)
    s = out["session"]
    for it in out["items"]:
        if it["question_id"] == question_id:
            it["box"] = 1
            it["wrong_count"] += 1
            it["last_seen_session"] = s
            return out
    out["items"].append({"question_id": question_id, "box": 1, "last_seen_session": s, "wrong_count": 1})
    return out
