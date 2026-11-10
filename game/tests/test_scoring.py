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


# Shared expectations with backend app/services/scoring.py (backend/tests/test_scoring_rules.py): 3 stars from 90%
# OR from max - SPEED_MAX (all questions right on the 1st try without hints + perfect timeline, any speed, L2);
# 2 stars from 70%, 1 from 50%.
STARS_TABLE = [(1100, 1100, 3), (990, 1100, 3), (900, 1100, 3), (899, 1100, 2), (770, 1100, 2), (769, 1100, 1),
               (550, 1100, 1), (549, 1100, 0), (0, 1100, 0), (1080, 1200, 3), (1000, 1200, 3), (999, 1200, 2),
               (840, 1200, 2), (839, 1200, 1), (10, 0, 0), (150, 150, 3), (134, 150, 2)]


@pytest.mark.parametrize("score,max_score,stars", STARS_TABLE)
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


def test_perfect_play_is_three_stars_at_any_speed(content):
    for ch in content.chapters:
        perfect = {q: {"correct": True, "attempts": 1, "hint_used": False} for q in ch.scored_question_ids}
        order = sorted(ch.timeline_event_ids, key=lambda e: ch.sort_keys()[e])
        res = scoring.run_result(perfect, ch.scored_question_ids, order, ch.sort_keys(), 99999)
        assert res["breakdown"]["speed"] == 0
        assert scoring.stars(res["score"], ch.max_score) == 3, ch.id
        one_second_try = dict(perfect, **{ch.scored_question_ids[0]: {"correct": True, "attempts": 2, "hint_used": False}})
        res = scoring.run_result(one_second_try, ch.scored_question_ids, order, ch.sort_keys(), 99999)
        assert scoring.stars(res["score"], ch.max_score) == 2, ch.id
