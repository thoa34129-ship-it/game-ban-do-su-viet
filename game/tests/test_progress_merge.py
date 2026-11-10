import json

import pytest

from conftest import TESTS_DIR
from logic import progress_merge as pm

CASES = json.loads((TESTS_DIR / "progress_cases.json").read_text(encoding="utf-8"))["cases"]
CH1 = "ch1_bach_dang_938"


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_shared_case_table(content, case):
    chapter = content.chapter(case["chapter_id"])
    before = json.loads(json.dumps(case["record_before"]))
    merged = pm.merge_chapter_local(case["record_before"], case["payload"], chapter)
    for key, value in case["expected"].items():
        assert merged[key] == value, (case["name"], key)
    assert case["record_before"] == before  # input never mutated


def _completed_record(content):
    ch = content.chapter(CH1)
    payload = {
        "completed_locations": list(ch.location_ids),
        "fragments": list(ch.fragment_ids),
        "answers": {q: {"correct": True, "attempts": 1, "hint_used": False} for q in ch.scored_question_ids},
        "timeline_order": list(ch.timeline_event_ids),
        "completed": True,
        "run": {"score": 1000, "breakdown": {"questions": 500, "timeline": 300, "speed": 200}},
        "play_time_s": 640,
    }
    return pm.merge_chapter_local(None, payload, ch)


def test_record_to_in_keys_match_chapter_progress_in(content):
    payload = pm.record_to_in(_completed_record(content))
    assert set(payload) == {"completed_locations", "fragments", "answers", "timeline_order", "completed", "run", "play_time_s"}
    assert payload["run"] == {"score": 1000, "breakdown": {"questions": 500, "timeline": 300, "speed": 200}}
    assert pm.record_to_in(pm.empty_record(CH1))["run"] is None


def test_record_to_in_roundtrip_from_empty(content):
    rec = _completed_record(content)
    assert pm.merge_chapter_local(None, pm.record_to_in(rec), content.chapter(CH1)) == rec


def test_record_to_in_roundtrip_idempotent(content):
    rec = _completed_record(content)
    assert pm.merge_chapter_local(rec, pm.record_to_in(rec), content.chapter(CH1)) == rec


def test_merge_returns_new_objects(content):
    rec = _completed_record(content)
    out = pm.merge_chapter_local(rec, pm.record_to_in(rec), content.chapter(CH1))
    assert out["completed_locations"] is not rec["completed_locations"]
    assert out["answers"] is not rec["answers"]
    assert out["answers"]["q1_dai_la_931"] is not rec["answers"]["q1_dai_la_931"]


def _run(**kw):
    run = {
        "run_id": "r", "started_at": 0, "active_time_s": 12.7, "base_play_time_s": 100,
        "completed_locations": [], "fragments": [], "answers": {}, "timeline_order": None,
        "submitted": False, "result": None,
    }
    run.update(kw)
    return run


def test_payload_from_run_unsubmitted(content):
    ch = content.chapter(CH1)
    p = pm.payload_from_run(_run(completed_locations=["l1_dai_la"], fragments=["f1_dai_la"]), ch)
    assert p == {
        "completed_locations": ["l1_dai_la"], "fragments": ["f1_dai_la"], "answers": {}, "timeline_order": None,
        "completed": False, "run": None, "play_time_s": 112,
    }


def test_payload_from_run_submitted(content):
    ch = content.chapter(CH1)
    result = {"score": 900, "breakdown": {"questions": 400, "timeline": 300, "speed": 200}}
    answers = {q: {"correct": True, "attempts": 1, "hint_used": False} for q in ch.scored_question_ids}
    run = _run(completed_locations=list(ch.location_ids), fragments=list(ch.fragment_ids), answers=answers,
               timeline_order=list(ch.timeline_event_ids), submitted=True, result=result)
    p = pm.payload_from_run(run, ch)
    assert p["completed"] is True and p["run"] == result and p["run"] is not result
    rec = pm.merge_chapter_local(None, p, ch)
    assert rec["completed"] and rec["best_score"] == 900 and rec["stars"] == 3  # 900 = 1100 - speed max (L2)


def test_run_of_unfinished_chapter_scores_nothing(content):
    """L1, same rule as the server: a run counts only once the chapter is completed."""
    ch = content.chapter(CH1)
    result = {"score": 1100, "breakdown": {"questions": 600, "timeline": 300, "speed": 200}}
    p = pm.payload_from_run(_run(completed_locations=["l1_dai_la"], submitted=True, result=result), ch)
    rec = pm.merge_chapter_local(None, dict(p, completed=True), ch)
    assert not rec["completed"] and rec["best_score"] == 0 and rec["best_breakdown"] is None
