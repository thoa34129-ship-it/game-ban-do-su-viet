from logic import review


def _item(qid, box=1, last=0, wrong=1):
    return {"question_id": qid, "box": box, "last_seen_session": last, "wrong_count": wrong}


def test_empty_queue_keeps_session():
    assert review.open_session({"session": 4, "items": []}) == (4, [])
    s, due = review.open_session({"session": 4, "items": [_item("q1")]}, lambda q: q == "other")
    assert (s, due) == (4, [])


def test_box1_always_due_and_order():
    state = {"session": 2, "items": [_item("b", 2, 2, 1), _item("z", 1, 2, 1), _item("a", 1, 2, 3)]}
    s, due = review.open_session(state)
    assert s == 3
    assert [d["question_id"] for d in due] == ["a", "z"]


def test_transitions():
    state = {"session": 1, "items": [_item("q", 1, 0, 1)]}
    st = review.answer_review(state, "q", True, 1)
    assert st["items"][0]["box"] == 2 and st["items"][0]["last_seen_session"] == 1
    st2 = review.answer_review(st, "q", False, 3)
    assert st2["items"][0] == {"question_id": "q", "box": 1, "last_seen_session": 3, "wrong_count": 2}
    st3 = review.answer_review({"session": 9, "items": [_item("q", 3, 5)]}, "q", True, 9)
    assert st3["items"] == []
    assert state["items"][0]["box"] == 1  # inputs never mutated


def test_quest_wrong_upsert():
    st = review.record_quest_wrong({"session": 5, "items": []}, "q")
    assert st["items"] == [{"question_id": "q", "box": 1, "last_seen_session": 5, "wrong_count": 1}]
    st = review.record_quest_wrong({"session": 6, "items": [_item("q", 3, 2, 2)]}, "q")
    assert st["items"] == [{"question_id": "q", "box": 1, "last_seen_session": 6, "wrong_count": 3}]


def _run_session(state, correct=True):
    s, due = review.open_session(state)
    state = review.with_session(state, s)
    for it in due:
        state = review.answer_review(state, it["question_id"], correct, s)
    return state, s, [d["question_id"] for d in due]


def test_ac16_sequence():
    state = review.record_quest_wrong(review.empty_state(), "q")
    state, s, due = _run_session(state)
    assert (s, due, state["items"][0]["box"]) == (1, ["q"], 2)
    state, s, due = _run_session(state)
    assert (s, due, state["items"][0]["box"]) == (3, ["q"], 3)
    state, s, due = _run_session(state)
    assert (s, due, state["items"]) == (7, ["q"], [])


def test_single_item_never_stuck():
    state = review.record_quest_wrong(review.empty_state(), "q")
    corrects = 0
    for _ in range(10):
        if not state["items"]:
            break
        s, due = review.open_session(state)
        assert [d["question_id"] for d in due] == ["q"]
        state, _, _ = _run_session(state)
        corrects += 1
    assert state["items"] == [] and corrects == 3
    assert review.open_session(state) == (state["session"], [])


def test_wrong_in_review_resets_to_box1_and_due_next():
    state = {"session": 3, "items": [_item("q", 3, 3, 1)]}
    state, s, due = _run_session(state, correct=False)
    assert state["items"][0]["box"] == 1
    s2, due2 = review.open_session(state)
    assert s2 == s + 1 and [d["question_id"] for d in due2] == ["q"]


def test_max_ten_per_session():
    state = {"session": 0, "items": [_item("q%02d" % i) for i in range(15)]}
    s, due = review.open_session(state)
    assert len(due) == 10
