"""Server-side scoring rules (§B11.2): stars from the score ratio, and breakdown clamps."""

from __future__ import annotations

TIMELINE_MAX = 300
SPEED_MAX = 200
QUESTION_POINTS = 100
SECOND_TRY_POINTS = 40
HINT_PENALTY = 25


def max_score(scored_questions: int) -> int:
    return QUESTION_POINTS * scored_questions + TIMELINE_MAX + SPEED_MAX


def stars(score: int, max_score_value: int) -> int:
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


def _clamp(value: int, hi: int) -> int:
    return max(0, min(int(value), hi))


def clamp_breakdown(breakdown: dict, scored_questions: int) -> dict:
    return {
        "questions": _clamp(breakdown.get("questions", 0), QUESTION_POINTS * scored_questions),
        "timeline": _clamp(breakdown.get("timeline", 0), TIMELINE_MAX),
        "speed": _clamp(breakdown.get("speed", 0), SPEED_MAX),
    }


# Same rules as game/logic/scoring.py and game/logic/timeline.py: the server recomputes the question and timeline
# components of a run from the stored answers and timeline order (L1).


def question_points(correct: bool, attempts: int, hint_used: bool) -> int:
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


def answer_points(answer: dict | None) -> int:
    if not answer:
        return 0
    return question_points(bool(answer["correct"]), int(answer["attempts"]), bool(answer["hint_used"]))


def questions_points(answers: dict, scored_question_ids) -> int:
    return sum(answer_points((answers or {}).get(qid)) for qid in scored_question_ids)


def timeline_points(order, sort_keys: dict) -> int:
    """TIMELINE_MAX * correct pairs / all pairs (pairs with equal sort_key are correct)."""
    if not order or any(e not in sort_keys for e in order):
        return 0  # no order, or a stored order with events that are no longer in the chapter
    n = len(order)
    if n < 2:
        return TIMELINE_MAX
    keys = [sort_keys[e] for e in order]
    good = sum(1 for i in range(n) for j in range(i + 1, n) if keys[i] <= keys[j])
    return int(round(TIMELINE_MAX * good / (n * (n - 1) // 2)))
