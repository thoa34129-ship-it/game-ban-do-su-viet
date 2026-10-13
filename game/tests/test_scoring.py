import pytest

from logic import scoring


@pytest.mark.parametrize(
    "correct,attempts,hint,expected",
    [
        (True, 1, False, 100),
        (True, 2, False, 40),
        (True, 3, False, 0),
        (False, 2, False, 0),
        (True, 1, True, 75),
        (True, 2, True, 15),
        (False, 2, True, 0),
    ],
)
def test_question_points(correct, attempts, hint, expected):
    assert scoring.question_points(correct, attempts, hint) == expected


def test_questions_points_only_scored_ids():
    answers = {
        "a": {"correct": True, "attempts": 1, "hint_used": False},
        "b": {"correct": True, "attempts": 2, "hint_used": True},
        "free": {"correct": True, "attempts": 1, "hint_used": False},
    }
    assert scoring.questions_points(answers, ["a", "b", "c"]) == 115


@pytest.mark.parametrize("t,expected", [(0, 200), (300, 200), (750, 100), (1200, 0), (5000, 0), (301, 200), (1199, 0)])
def test_speed_points(t, expected):
    assert scoring.speed_points(t) == expected


# Shared expectations with backend app/services/scoring.py (stars thresholds 0.9 / 0.7 / 0.5).
@pytest.mark.parametrize(
    "score,max_score,stars",
    [(1100, 1100, 3), (990, 1100, 3), (989, 1100, 2), (770, 1100, 2), (769, 1100, 1), (550, 1100, 1), (549, 1100, 0),
     (0, 1100, 0), (1080, 1200, 3), (10, 0, 0)],
)
def test_stars_table(score, max_score, stars):
    assert scoring.stars(score, max_score) == stars


def test_max_score_and_clamp():
    assert scoring.max_score(6) == 1100
    assert scoring.clamp_breakdown({"questions": 900, "timeline": 400, "speed": -5}, 6) == {
        "questions": 600, "timeline": 300, "speed": 0}


def test_run_result_sums_breakdown():
    keys = {"e1": 1, "e2": 2, "e3": 3}
    res = scoring.run_result({"q": {"correct": True, "attempts": 1, "hint_used": False}}, ["q"], ["e1", "e2", "e3"], keys, 100)
    assert res == {"score": 600, "breakdown": {"questions": 100, "timeline": 300, "speed": 200}}
