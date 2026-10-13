import copy
import subprocess
import sys
import unicodedata

from content import loader


def test_bundle_to_models(content, bundle_dict):
    assert content.schema_version == 1
    assert content.content_version == bundle_dict["content_version"]
    assert [c.order for c in content.chapters] == sorted(c.order for c in content.chapters)
    ch1 = content.chapters[0]
    loc = ch1.location_by_id["l1_dai_la"]
    assert isinstance(loc.lon, float) and loc.map_offset == (-30, 20)
    assert loc.fragment.id == "f1_dai_la"
    q = ch1.question_by_id["q1_dai_la_931"]
    assert q.type == "mcq" and isinstance(q.answer, int) and len(q.options) == 4
    order_q = [q for q in ch1.questions if q.type == "order"][0]
    assert isinstance(order_q.answer, tuple)
    assert ch1.scored_questions == ch1.question_count == len(ch1.scored_question_ids)
    assert content.question_by_id["q1_dai_la_931"] is q
    assert len(content.sources) >= 8 and len(content.characters) >= 1


def test_nfc_normalization(bundle_dict):
    data = copy.deepcopy(bundle_dict)
    decomposed = unicodedata.normalize("NFD", "Thành Đại La")
    assert decomposed != "Thành Đại La"
    data["chapters"][0]["locations"][0]["name"] = decomposed
    c = loader.load_bundle(data)
    assert c.chapters[0].locations[0].name == "Thành Đại La"


def test_check_bundle(bundle_dict):
    assert loader.check_bundle(bundle_dict)
    assert not loader.check_bundle(None)
    assert not loader.check_bundle({"schema_version": 1})
    bad = copy.deepcopy(bundle_dict)
    bad["schema_version"] = 2
    assert not loader.check_bundle(bad)
    bad = copy.deepcopy(bundle_dict)
    bad["chapters"] = []
    assert not loader.check_bundle(bad)
    bad = copy.deepcopy(bundle_dict)
    del bad["chapters"][0]["locations"][0]["fragment"]
    assert not loader.check_bundle(bad)


def test_n10_filtering(content):
    ch1 = content.chapters[0]
    act = loader.active_ids(ch1)
    stored = ["l1_dai_la", "l_removed", "l1_dai_la", "l1_ai_chau"]
    assert loader.filter_ids(stored, act.location_ids) == ["l1_dai_la", "l1_ai_chau"]
    assert stored == ["l1_dai_la", "l_removed", "l1_dai_la", "l1_ai_chau"]  # untouched
    answers = {"q1_dai_la_931": {"correct": True, "attempts": 1, "hint_used": False}, "q_gone": {}}
    assert list(loader.filter_answers(answers, act.question_ids)) == ["q1_dai_la_931"]
    assert loader.filter_timeline(list(ch1.timeline_event_ids), act.timeline_event_ids) == ch1.timeline_event_ids
    assert loader.filter_timeline(ch1.timeline_event_ids[:-1] + ["ev_gone"], act.timeline_event_ids) is None
    assert loader.filter_timeline(None, act.timeline_event_ids) is None
    review = {"session": 3, "items": [{"question_id": "q1_dai_la_931"}, {"question_id": "q_gone"}]}
    assert loader.filter_review(review, content.question_by_id) == {"session": 3, "items": [{"question_id": "q1_dai_la_931"}]}


def test_pure_modules_import_without_pygame():
    code = (
        "import sys; sys.modules['pygame'] = None\n"
        "import content.loader, content.models\n"
        "import logic.scoring, logic.timeline, logic.review, logic.unlocks, logic.geo, logic.pathfinding\n"
        "import logic.progress_merge, core.config\n"
        "print('ok')\n"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=".")
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "ok"
