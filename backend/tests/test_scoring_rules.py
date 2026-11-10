"""Server scoring rules == game rules (game/logic/scoring.py, game/logic/timeline.py): stars (L2), question and
timeline points used by the L1 recomputation. The game modules are imported from game/ for a parity check."""

from __future__ import annotations

import importlib
import itertools
import sys

import pytest

from app.services import scoring
from conftest import REPO_DIR


@pytest.fixture(scope="module")
def game_scoring():
    game_dir = str(REPO_DIR / "game")
    saved = {k: sys.modules.pop(k) for k in list(sys.modules) if k == "logic" or k.startswith("logic.")}
    sys.path.insert(0, game_dir)
    try:
        yield importlib.import_module("logic.scoring")
    finally:
        sys.path.remove(game_dir)
        for k in [k for k in sys.modules if k == "logic" or k.startswith("logic.")]:
            del sys.modules[k]
        sys.modules.update(saved)


def test_constants_match(game_scoring):
    for name in ("QUESTION_POINTS", "SECOND_TRY_POINTS", "HINT_PENALTY", "TIMELINE_MAX", "SPEED_MAX"):
        assert getattr(scoring, name) == getattr(game_scoring, name), name


def test_stars_match_for_every_score(game_scoring):
    for max_score in (0, 150, 600, 1100, 1200, 1300, 2500):
        for score in range(0, max_score + 1):
            assert scoring.stars(score, max_score) == game_scoring.stars(score, max_score), (score, max_score)


@pytest.mark.parametrize("score,max_score,stars", [(900, 1100, 3), (899, 1100, 2), (1000, 1200, 3), (999, 1200, 2),
                                                   (770, 1100, 2), (550, 1100, 1), (549, 1100, 0), (10, 0, 0)])
def test_stars_table(score, max_score, stars):
    assert scoring.stars(score, max_score) == stars


def test_question_points_match(game_scoring):
    for correct, attempts, hint in itertools.product((True, False), range(0, 11), (True, False)):
        assert scoring.question_points(correct, attempts, hint) == game_scoring.question_points(correct, attempts, hint)


def test_timeline_points_match_including_ties(game_scoring):
    keys = {"a": 1, "b": 2, "c": 2, "d": 3, "e": 4}
    for order in itertools.permutations(keys):
        assert scoring.timeline_points(list(order), keys) == game_scoring.timeline_points(list(order), keys), order
    assert scoring.timeline_points(["a", "c", "b", "d", "e"], keys) == 300
    assert scoring.timeline_points(None, keys) == 0
    assert scoring.timeline_points(["a", "zz"], keys) == 0
