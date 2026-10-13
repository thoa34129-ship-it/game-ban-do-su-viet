from logic import unlocks


def test_location_states_chain(content):
    ch1 = content.chapters[0]
    states = unlocks.location_states(ch1, [])
    assert states["l1_dai_la"] == unlocks.AVAILABLE
    assert states["l1_ai_chau"] == unlocks.LOCKED
    states = unlocks.location_states(ch1, ["l1_dai_la"])
    assert states["l1_dai_la"] == unlocks.COMPLETED and states["l1_ai_chau"] == unlocks.AVAILABLE
    assert unlocks.missing_requirements(ch1.location_by_id["l1_cua_bien"], []) == ["l1_ai_chau"]
    assert unlocks.first_available(ch1, ["l1_dai_la"]).id == "l1_ai_chau"


def test_timeline_available_only_when_all_done(content):
    ch1 = content.chapters[0]
    assert not unlocks.timeline_available(ch1, ch1.location_ids[:-1])
    assert unlocks.timeline_available(ch1, ch1.location_ids)
    assert unlocks.remaining_locations(ch1, ch1.location_ids[:3]) == ch1.location_ids[3:]


def test_attempted_state_and_pass_rule(content):
    ch1 = content.chapters[0]
    states = unlocks.location_states(ch1, ["l1_dai_la"], ["l1_ai_chau", "l1_cua_bien", "l1_dai_la"])
    assert states["l1_ai_chau"] == unlocks.ATTEMPTED          # available + failed attempt
    assert states["l1_cua_bien"] == unlocks.LOCKED            # still locked: requirements win
    assert states["l1_dai_la"] == unlocks.COMPLETED           # completed wins
    assert unlocks.first_available(ch1, ["l1_dai_la"], ["l1_ai_chau"]).id == "l1_ai_chau"
    assert unlocks.location_state(ch1.location_by_id["l1_ai_chau"], ["l1_dai_la"]) == unlocks.AVAILABLE
    ok = {"correct": True, "attempts": 2, "hint_used": True}
    bad = {"correct": False, "attempts": 2, "hint_used": False}
    assert unlocks.location_passed({"a": ok, "b": ok}, ["a", "b"])
    assert not unlocks.location_passed({"a": ok, "b": bad}, ["a", "b"])
    assert not unlocks.location_passed({"a": ok}, ["a", "b"])  # an unanswered question is not evidence
    assert unlocks.location_passed({}, [])


def test_chapter_unlocks_read_record(content):
    ids = [c.id for c in content.chapters]
    assert unlocks.unlocked_chapters(content.chapters, {}) == ids[:1]
    assert unlocks.unlocked_chapters(content.chapters, {ids[0]: {"completed": True}}) == ids[:2]
    assert unlocks.unlocked_chapters(content.chapters, {ids[0]: {"completed": True}, ids[1]: {"completed": True}}) == ids
    assert unlocks.unlocked_chapters(content.chapters, {ids[0]: {"completed": False}}) == ids[:1]
