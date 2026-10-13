from logic import timeline

KEYS = {"a": 931, "b": 937, "c": 938, "d": 939, "e": 940}


def test_full_order_scores_300():
    assert timeline.timeline_points(["a", "b", "c", "d", "e"], KEYS) == 300


def test_reversed_order_scores_zero():
    assert timeline.timeline_points(["e", "d", "c", "b", "a"], KEYS) == 0


def test_partial_order():
    # one adjacent swap: 9 of 10 pairs correct -> 270
    assert timeline.timeline_points(["b", "a", "c", "d", "e"], KEYS) == 270


def test_ties_always_correct():
    keys = {"x": 1, "y": 1, "z": 2}
    assert timeline.timeline_points(["y", "x", "z"], keys) == 300
    assert timeline.correct_pairs(["z", "x", "y"], keys) == 1


def test_card_marks():
    assert timeline.card_marks(["a", "c", "b", "d", "e"], KEYS) == [True, False, False, True, True]


def test_initial_tray_never_solved():
    for seed in range(50):
        tray = timeline.initial_tray(list(KEYS), KEYS, seed)
        assert sorted(tray) == sorted(KEYS)
        assert timeline.timeline_points(tray, KEYS) < 300


def test_initial_tray_all_ties_falls_back_to_reverse():
    keys = {"x": 5, "y": 5}
    assert timeline.initial_tray(["x", "y"], keys, 1) == ["y", "x"]
