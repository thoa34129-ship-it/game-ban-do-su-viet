"""Scoring rules (§B11.2). Pure; mirrors backend app/services/scoring.py for stars and clamps."""

from logic import timeline as _timeline

QUESTION_POINTS = 100
SECOND_TRY_POINTS = 40
HINT_PENALTY = 25
TIMELINE_MAX = _timeline.TIMELINE_MAX
SPEED_MAX = 200
SPEED_FULL_S = 300
SPEED_ZERO_S = 1200


def question_points(correct, attempts, hint_used):
    """100 on the 1st attempt, 40 on the 2nd, else 0; a hint costs 25 (floored at 0)."""
    if not correct:
        base = 0
    elif attempts <= 1:
        base = QUESTION_POINTS
    elif attempts == 2:
        base = SECOND_TRY_POINTS
    else:
        base = 0
    if hint_used:
        base -= HINT_PENALTY
    return max(0, base)


def questions_points(answers, scored_question_ids):
    total = 0
    for qid in scored_question_ids:
        a = (answers or {}).get(qid)
        if a:
            total += question_points(bool(a["correct"]), int(a["attempts"]), bool(a["hint_used"]))
    return total


def timeline_points(order, sort_keys):
    return _timeline.timeline_points(order, sort_keys)


def speed_points(active_seconds):
    t = float(active_seconds)
    if t <= SPEED_FULL_S:
        return SPEED_MAX
    if t >= SPEED_ZERO_S:
        return 0
    return int(round(SPEED_MAX * (SPEED_ZERO_S - t) / (SPEED_ZERO_S - SPEED_FULL_S)))


def max_score(scored_questions):
    return QUESTION_POINTS * scored_questions + TIMELINE_MAX + SPEED_MAX


def stars(score, max_score_value):
    """3 stars from 90% of the maximum OR from the maximum without speed points (every question right on the
    1st try without hints + a perfect timeline is 3 stars at any speed); 2 from 70%, 1 from 50%."""
    if max_score_value <= 0:
        return 0
    ratio = score / max_score_value
    if ratio >= 0.90 or (max_score_value > SPEED_MAX and score >= max_score_value - SPEED_MAX):
        return 3
    if ratio >= 0.70:
        return 2
    if ratio >= 0.50:
        return 1
    return 0


def _clamp(value, hi):
    return max(0, min(int(value), hi))


def clamp_breakdown(breakdown, scored_questions):
    return {
        "questions": _clamp(breakdown.get("questions", 0), QUESTION_POINTS * scored_questions),
        "timeline": _clamp(breakdown.get("timeline", 0), TIMELINE_MAX),
        "speed": _clamp(breakdown.get("speed", 0), SPEED_MAX),
    }


def run_result(answers, scored_question_ids, timeline_order, sort_keys, active_seconds):
    """{score, breakdown} for a submitted run."""
    breakdown = {
        "questions": questions_points(answers, scored_question_ids),
        "timeline": timeline_points(timeline_order, sort_keys),
        "speed": speed_points(active_seconds),
    }
    return {"score": sum(breakdown.values()), "breakdown": breakdown}
