"""Server-side scoring rules (§B11.2): stars from the score ratio, and breakdown clamps."""

from __future__ import annotations

TIMELINE_MAX = 300
SPEED_MAX = 200
QUESTION_POINTS = 100


def max_score(scored_questions: int) -> int:
    return QUESTION_POINTS * scored_questions + TIMELINE_MAX + SPEED_MAX


def stars(score: int, max_score_value: int) -> int:
    if max_score_value <= 0:
        return 0
    ratio = score / max_score_value
    if ratio >= 0.90:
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
