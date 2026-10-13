"""Scene smoke tests: every scene runs 30 frames with an offline session and synthetic key/mouse/finger events,
plus a scripted chapter-1 run (AC 13): a location fails ("Chưa đủ chứng cứ", no fragment) and passes on retry,
the rest are completed -> timeline submitted in the correct order -> timeline points 300 -> record.completed and
chapter 2 unlocked; then a replay with a perfect path raises the best score. Also: retry reshuffle, the fail
screen + reload of the attempted state, and the "Cách chơi" overlay shown once."""

import pygame
import pytest

from core.session import MODE_OFFLINE
from fakes import MemStorage
from logic import timeline as tl
from logic import unlocks
from net.api import GameApi
from net.offline_client import OfflineApiClient
from scenes import App
from scenes.chapter_select import ChapterSelectScene
from scenes.leaderboard import OFFLINE_TEXT, LeaderboardScene
from scenes.menu import MenuScene, chapter_records
from scenes.merge_prompt import MergePromptScene
from scenes.quest import (DOCUMENTS, EVENTS, EXIT_PASSED_TEXT, EXIT_SAVED_TEXT, FAILED, QUESTION, REWARD,
                          QuestScene, arrangement,
                          correct_answer_text, quest_arrangement, quest_seed)
from scenes.results import ResultsScene
from scenes.review import ReviewScene
from scenes.settings import SettingsScene
from scenes.sources import SourcesScene
from scenes.stats import StatsScene
from scenes.timeline import TimelineScene
from scenes.tutorial import STEPS as TUTORIAL_STEPS
from scenes.tutorial import TutorialScene
from scenes.world_map import CANT_REACH, WorldMapScene
from ui import theme

CH1 = "ch1_bach_dang_938"
CH2 = "ch2_nguyen_mong_3"
DT = 1 / 60.0


def key(k, mod=0):
    return [pygame.event.Event(pygame.KEYDOWN, key=k, mod=mod, unicode="", scancode=0),
            pygame.event.Event(pygame.KEYUP, key=k, mod=mod, unicode="", scancode=0)]


def click(pos):
    return [pygame.event.Event(pygame.MOUSEMOTION, pos=pos, rel=(0, 0), buttons=(0, 0, 0), touch=False),
            pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=1, touch=False),
            pygame.event.Event(pygame.MOUSEBUTTONUP, pos=pos, button=1, touch=False)]


def tap(x, y):
    kw = dict(x=x, y=y, dx=0.0, dy=0.0, finger_id=0, touch_id=0, pressure=1.0)
    return [pygame.event.Event(pygame.FINGERDOWN, **kw), pygame.event.Event(pygame.FINGERMOTION, **kw),
            pygame.event.Event(pygame.FINGERUP, **kw)]


SYNTHETIC = [
    key(pygame.K_TAB), key(pygame.K_DOWN), key(pygame.K_UP), key(pygame.K_RIGHT), key(pygame.K_LEFT),
    key(pygame.K_1), key(pygame.K_2), key(pygame.K_h), key(pygame.K_w), key(pygame.K_d), key(pygame.K_e),
    key(pygame.K_TAB, pygame.KMOD_SHIFT), key(pygame.K_BACKSPACE), key(pygame.K_PAGEDOWN),
    click((640, 360)), click((300, 200)), click((1100, 600)), tap(0.5, 0.5), tap(0.2, 0.8),
    [pygame.event.Event(pygame.MOUSEWHEEL, x=0, y=-1, flipped=False, touch=False)],
    key(pygame.K_RETURN), key(pygame.K_SPACE),
]


@pytest.fixture(scope="module")
def screen():
    pygame.init()
    return pygame.display.set_mode((1280, 720))


def make_app(screen, tutorial_seen=True, storage=None):
    app = App(screen, storage=storage if storage is not None else MemStorage(), api=GameApi(OfflineApiClient()),
              is_web=False)
    if tutorial_seen:
        app.settings["tutorial_seen"] = True  # the "Cách chơi" overlay has its own test
    app.start()
    for _ in range(60):
        app.step(DT, [])
        if app.session is not None and isinstance(app.scenes.top, MenuScene):
            break
    assert app.session is not None and app.session.mode == MODE_OFFLINE
    assert isinstance(app.scenes.top, MenuScene)
    return app


@pytest.fixture()
def app(screen):
    return make_app(screen)


def run_frames(app, n, events=None):
    for i in range(n):
        app.step(DT, (events[i] if events and i < len(events) else []))


def test_theme_contrast():
    for fg, bg in theme.TEXT_PAIRS:
        assert theme.contrast(fg, bg) >= 4.5, (fg, bg, theme.contrast(fg, bg))
    assert theme.FONT_SMALL >= 18


def test_boot_reaches_menu_offline(app):
    assert app.session.badge == "Ngoại tuyến"
    assert app.scenes.top.status_line() == "Chế độ khách"


class _FakeFlow:
    def __init__(self):
        self.calls = []

    def accept_merge(self):
        self.calls.append("accept")

    def skip_merge(self):
        self.calls.append("skip")


SCENES = {
    "menu": lambda app: MenuScene(app),
    "chapter_select": lambda app: ChapterSelectScene(app),
    "world_map": lambda app: WorldMapScene(app, CH1),
    "quest": lambda app: QuestScene(app, CH1, "l1_dai_la"),
    "timeline": lambda app: TimelineScene(app, CH1),
    "results": lambda app: ResultsScene(app, CH1, {"score": 900, "breakdown": {"questions": 400, "timeline": 300,
                                                                              "speed": 200}}, None),
    "review": lambda app: ReviewScene(app, None),
    "stats": lambda app: StatsScene(app),
    "leaderboard": lambda app: LeaderboardScene(app),
    "settings": lambda app: SettingsScene(app),
    "merge_prompt": lambda app: MergePromptScene(app, _FakeFlow()),
    "sources": lambda app: SourcesScene(app),
}


@pytest.mark.parametrize("name", sorted(SCENES))
def test_scene_smoke(app, name):
    app.chapter_id = CH1
    app.session.save.ensure_run(CH1)
    scene = SCENES[name](app)
    app.scenes.reset(MenuScene(app), scene)
    run_frames(app, 5)
    assert app.scenes.top is scene
    run_frames(app, 30, SYNTHETIC)  # events may navigate away; no exception is the assertion
    assert app.scenes.top is not None


def test_leaderboard_offline_message(app):
    scene = LeaderboardScene(app)
    app.scenes.push(scene)
    run_frames(app, 2)
    assert scene.state == "offline" and OFFLINE_TEXT == "Cần kết nối mạng để xem bảng xếp hạng"


def test_far_sea_click_shows_toast(app):
    app.open_chapter(CH1)
    run_frames(app, 2)
    wm = app.scenes.top
    assert isinstance(wm, WorldMapScene)
    x, y = wm.world.proj.project(113.0, 14.0)  # open sea, far from land
    assert wm.click_world((x, y)) is False
    assert CANT_REACH in app.toasts.texts
    assert not wm.player.path


def _answer_current(quest):
    panel = quest.panel
    q = panel.q
    if q.type == "mcq":
        panel.choose(panel.correct_display_index())
    else:
        panel.submit_order(list(q.answer))
    assert panel.done and panel.correct


def _fail_current(quest):
    """Both attempts wrong: the question ends wrong (correct answer revealed)."""
    panel = quest.panel
    q = panel.q
    if q.type == "mcq":
        wrong = [i for i in range(len(panel.display)) if i != panel.correct_display_index()]
        panel.choose(wrong[0])
        panel.choose(wrong[1])
    else:
        bad = list(q.answer[1:]) + list(q.answer[:1])
        panel.submit_order(bad)
        panel.submit_order(bad)
    assert panel.done and not panel.correct


def _to_questions(app, quest):
    for _ in range(200):  # dialogue (typewriter: first Enter completes the line) and documents
        if quest.state in (QUESTION, REWARD, FAILED):
            return
        run_frames(app, 1, [key(pygame.K_RETURN)])


def _answer_all(app, quest, fail_first=False):
    """Answer every question of the location; with fail_first the first question ends wrong."""
    first = True
    while quest.state == QUESTION:
        if fail_first and first:
            _fail_current(quest)
        else:
            _answer_current(quest)
        first = False
        run_frames(app, 1, [key(pygame.K_RETURN)])


def _next_available(save, chapter):
    run = save.run(CH1)
    avail = [loc for loc in chapter.locations
             if unlocks.location_state(loc, run["completed_locations"]) == unlocks.AVAILABLE]
    assert avail
    return avail[0]


def _play_perfect(app, wm, loc):
    wm.interact(wm.nodes.by_id[loc.id])
    run_frames(app, 2)
    quest = app.scenes.top
    assert isinstance(quest, QuestScene) and quest.loc.id == loc.id
    _to_questions(app, quest)
    _answer_all(app, quest)
    assert quest.state == REWARD
    assert loc.id in app.session.save.run(CH1)["completed_locations"]
    run_frames(app, 1, [key(pygame.K_RETURN)])
    assert app.scenes.top is wm


def _submit_timeline(app, wm):
    run_frames(app, 2)
    assert wm.timeline_available() and wm.btn_timeline.enabled
    run_frames(app, 1, [key(pygame.K_t)])
    tls = app.scenes.top
    assert isinstance(tls, TimelineScene)
    assert tl.timeline_points(tls.tray, tls.sort_keys) < 300  # the tray never starts solved
    for i, eid in enumerate(tl.correct_order(tls.ids, tls.sort_keys)):
        tls.place(eid, i)
    assert tls.full and tls.btn_check.enabled
    tls.submit()
    assert tls.result["breakdown"]["timeline"] == 300
    return tls


def test_chapter1_scripted_run(app):
    """Run 1: a location fails ("Chưa đủ chứng cứ") then passes on retry via "Đọc lại tư liệu", another fails and
    is retried from the map ("Về bản đồ", "!" node); the score keeps the first attempts. Run 2 (replay): perfect."""
    save = app.session.save
    content = app.session.content
    chapter = content.chapter(CH1)
    app.open_chapter(CH1)
    run_frames(app, 3)
    wm = app.scenes.top
    assert isinstance(wm, WorldMapScene) and not wm.view_only
    assert not wm.btn_timeline.enabled

    # --- location 1: fail, then "Đọc lại tư liệu" (Enter) and pass
    loc = _next_available(save, chapter)
    wm.interact(wm.nodes.by_id[loc.id])
    run_frames(app, 2)
    quest = app.scenes.top
    _to_questions(app, quest)
    first_q = quest.panel.q
    first_pos = quest.panel.correct_display_index() if first_q.type == "mcq" else list(quest.panel.rows)
    _answer_all(app, quest, fail_first=True)
    assert quest.state == FAILED and [q.id for q in quest.failed] == [first_q.id]
    run = save.run(CH1)
    assert loc.id not in run["completed_locations"] and loc.fragment.id not in run["fragments"]
    assert save.location_attempts(CH1, loc.id) == 1
    assert run["answers"][first_q.id]["correct"] is False
    assert loc.id not in save.record(CH1)["completed_locations"]  # merged + written, nothing awarded
    assert sum(it["question_id"] == first_q.id for it in save.review["items"]) == 1
    run_frames(app, 1, [key(pygame.K_RETURN)])  # focused button: "Đọc lại tư liệu"
    assert quest.state in (DOCUMENTS, EVENTS) and quest.retry == 1 and quest.answers == {}
    _to_questions(app, quest)
    assert quest.panel.q.id == first_q.id
    if first_q.type == "mcq":
        assert quest.panel.correct_display_index() != first_pos  # reshuffled: positions cannot be memorised
    else:
        assert list(quest.panel.rows) != first_pos
    _answer_all(app, quest)
    assert quest.state == REWARD
    run = save.run(CH1)
    assert loc.id in run["completed_locations"] and loc.fragment.id in run["fragments"]
    assert run["answers"][first_q.id] == {"correct": False, "attempts": 2, "hint_used": False}  # first attempt kept
    run_frames(app, 1, [key(pygame.K_RETURN)])
    assert app.scenes.top is wm

    # --- location 2: fail, "Về bản đồ" (Esc) -> "!" node, then retry from the map
    loc2 = _next_available(save, chapter)
    wm.interact(wm.nodes.by_id[loc2.id])
    run_frames(app, 2)
    quest = app.scenes.top
    _to_questions(app, quest)
    _answer_all(app, quest, fail_first=True)
    assert quest.state == FAILED
    run_frames(app, 1, [key(pygame.K_ESCAPE)])
    run_frames(app, 2)
    assert app.scenes.top is wm
    assert any("Chưa đủ chứng cứ" in t for t in app.toasts.texts)
    assert wm.attempted_ids() == [loc2.id] and wm.nodes.by_id[loc2.id].state == unlocks.ATTEMPTED
    assert not wm.timeline_available()
    wm.interact(wm.nodes.by_id[loc2.id])
    run_frames(app, 2)
    quest = app.scenes.top
    assert isinstance(quest, QuestScene) and quest.retry == 1
    _to_questions(app, quest)
    _answer_all(app, quest)
    assert quest.state == REWARD
    run_frames(app, 1, [key(pygame.K_RETURN)])
    assert app.scenes.top is wm and wm.nodes.by_id[loc2.id].state == unlocks.COMPLETED

    for _ in range(len(chapter.locations) - 2):
        _play_perfect(app, wm, _next_available(save, chapter))
    assert not chapter_records(app.session)[CH1]["completed"]
    tls = _submit_timeline(app, wm)
    # not farmable: the two questions failed on the first attempt score 0 although they were retried correctly
    assert tls.result["breakdown"]["questions"] == 100 * (chapter.scored_questions - 2)
    first_score = tls.result["score"]
    run_frames(app, 1, [key(pygame.K_RETURN)])
    results = app.scenes.top
    assert isinstance(results, ResultsScene)
    rec = save.record(CH1)
    assert rec["completed"] and rec["timeline_order"] is not None and rec["best_score"] == first_score
    assert CH2 in unlocks.unlocked_chapters(content.chapters, chapter_records(app.session))
    assert results.next_id == CH2 and results.btn_next.enabled and results.new_best
    run_frames(app, 10)
    # Bản đồ -> the completed-chapter modal; replay creates a fresh run and keeps the record
    results.to_map()
    run_frames(app, 2)
    assert app.scenes.top is wm and wm.view_only and wm.modal is not None
    wm.replay()
    assert save.run(CH1)["completed_locations"] == [] and save.record(CH1)["completed"]
    assert save.run(CH1)["location_attempts"] == {} and wm.attempted_ids() == []

    # --- run 2: perfect path
    for _ in range(len(chapter.locations)):
        _play_perfect(app, wm, _next_available(save, chapter))
    tls = _submit_timeline(app, wm)
    assert tls.result["breakdown"]["questions"] == 100 * chapter.scored_questions
    assert save.record(CH1)["best_score"] == tls.result["score"] > first_score
    run_frames(app, 1, [key(pygame.K_RETURN)])
    assert isinstance(app.scenes.top, ResultsScene)
    # next chapter opens from Results
    app.open_chapter(CH2)
    run_frames(app, 2)
    assert isinstance(app.scenes.top, WorldMapScene) and app.scenes.top.cid == CH2


def test_retry_reshuffle_moves_answers(content):
    """Seed includes the retry count; with the previous seed the correct mcq button always moves and an order
    question never repeats its starting rows."""
    assert quest_seed("r", "q", 0) == "r:q:0" and quest_seed("r", "q", 1) == "r:q:1"
    checked = 0
    for ch in content.chapters:
        for q in ch.questions:
            for run_id in ("a", "b", "c", "d"):
                assert quest_arrangement(q, run_id, 0) == arrangement(q, quest_seed(run_id, q.id, 0))
                for retry in range(1, 5):
                    prev, cur = quest_arrangement(q, run_id, retry - 1), quest_arrangement(q, run_id, retry)
                    assert sorted(cur) == list(range(len(q.options)))
                    if q.type == "mcq":
                        assert cur.index(q.answer) != prev.index(q.answer)
                    else:
                        assert cur != list(q.answer) and (cur != prev or len(q.options) < 3)
                    checked += 1
    assert checked > 0


def test_fail_screen_lists_wrong_answers_and_reload_keeps_state(screen):
    storage = MemStorage()
    app = make_app(screen, storage=storage)
    app.open_chapter(CH1)
    run_frames(app, 2)
    wm = app.scenes.top
    wm.open_quest("l1_dai_la")
    run_frames(app, 2)
    quest = app.scenes.top
    _to_questions(app, quest)
    q = quest.panel.q
    _answer_all(app, quest, fail_first=True)
    assert quest.state == FAILED
    run_frames(app, 3)  # draws the fail screen
    assert quest._subtitle().endswith("[Chưa đủ chứng cứ]")
    assert correct_answer_text(q) == q.options[q.answer]
    assert [b.label for b in quest.fail_focus.buttons] == ["Đọc lại tư liệu (Enter)", "Về bản đồ (Esc)"]
    quest.btn_map.activate()
    run_frames(app, 2)
    assert app.scenes.top is wm and wm.nodes.by_id["l1_dai_la"].state == unlocks.ATTEMPTED
    # reload (offline): a new App on the same storage keeps the "!" state and the first-attempt answer
    again = make_app(screen, storage=storage)
    again.open_chapter(CH1)
    run_frames(again, 2)
    wm2 = again.scenes.top
    assert wm2.attempted_ids() == ["l1_dai_la"] and wm2.nodes.by_id["l1_dai_la"].state == unlocks.ATTEMPTED
    assert again.session.save.run(CH1)["answers"][q.id]["correct"] is False
    assert again.session.save.run(CH1)["fragments"] == []


def test_tutorial_shown_once_and_reopenable(screen):
    storage = MemStorage()
    app = make_app(screen, tutorial_seen=False, storage=storage)
    app.open_chapter(CH1)
    run_frames(app, 3)
    assert isinstance(app.scenes.top, TutorialScene)
    run_frames(app, 2)  # draws over the map
    run_frames(app, 1, [key(pygame.K_RETURN)])
    assert isinstance(app.scenes.top, WorldMapScene)
    assert app.settings["tutorial_seen"] is True
    assert '"tutorial_seen": true' in storage.data["settings"]
    app.go_menu()
    run_frames(app, 2)
    app.open_chapter(CH1)
    run_frames(app, 3)
    assert isinstance(app.scenes.top, WorldMapScene)  # not shown again
    again = make_app(screen, tutorial_seen=False, storage=storage)  # the flag survives a restart
    assert again.settings["tutorial_seen"] is True
    settings = SettingsScene(app)
    app.scenes.push(settings)
    run_frames(app, 2)
    settings.btn_howto.activate()
    run_frames(app, 2)
    assert isinstance(app.scenes.top, TutorialScene)
    run_frames(app, 1, [key(pygame.K_ESCAPE)])
    assert app.scenes.top is settings
    for _, line in TUTORIAL_STEPS:
        assert line and theme.FONT_BODY >= 18


def test_quest_escape_does_not_complete(app):
    app.open_chapter(CH1)
    run_frames(app, 2)
    wm = app.scenes.top
    wm.open_quest("l1_dai_la")
    run_frames(app, 2)
    quest = app.scenes.top
    run_frames(app, 1, [key(pygame.K_ESCAPE)])
    assert quest.modal is not None
    run_frames(app, 2, [key(pygame.K_RIGHT), key(pygame.K_RETURN)])  # focus "Thoát" and confirm
    assert app.scenes.top is wm
    assert "l1_dai_la" not in (app.session.save.run(CH1)["completed_locations"])
    # nothing answered yet: nothing is stored, no "!" state, the layout is unchanged
    assert app.session.save.location_attempts(CH1, "l1_dai_la") == 0 and wm.attempted_ids() == []


def _open_l1(app):
    app.open_chapter(CH1)
    run_frames(app, 2)
    wm = app.scenes.top
    wm.open_quest("l1_dai_la")
    run_frames(app, 2)
    quest = app.scenes.top
    _to_questions(app, quest)
    return wm, quest


def _thoat(app, quest, expected_text):
    run_frames(app, 1, [key(pygame.K_ESCAPE)])
    assert quest.modal is not None and quest.modal.message == expected_text
    quest.modal.buttons[1].activate()  # "Thoát"
    run_frames(app, 2)


def test_quest_exit_after_failed_question_counts_as_attempt(app):
    """Esc -> "Thoát" after a question ended wrong cannot reset the first attempt: the answer stays wrong, the
    retry count goes up (new layout), the node gets "!" and the question enters the review queue once."""
    save = app.session.save
    wm, quest = _open_l1(app)
    q = quest.panel.q
    first_pos = quest.panel.correct_display_index() if q.type == "mcq" else list(quest.panel.rows)
    _fail_current(quest)
    _thoat(app, quest, EXIT_SAVED_TEXT)
    assert app.scenes.top is wm and any("Chưa đủ chứng cứ" in t for t in app.toasts.texts)
    run = save.run(CH1)
    assert run["answers"][q.id] == {"correct": False, "attempts": 2, "hint_used": False}
    assert "pending_attempt" not in run and "l1_dai_la" not in run["completed_locations"]
    assert save.location_attempts(CH1, "l1_dai_la") == 1 and wm.attempted_ids() == ["l1_dai_la"]
    assert wm.nodes.by_id["l1_dai_la"].state == unlocks.ATTEMPTED
    assert sum(it["question_id"] == q.id for it in save.review["items"]) == 1
    # re-enter: another arrangement; even a perfect retry keeps the first (wrong) answer for the score
    wm.open_quest("l1_dai_la")
    run_frames(app, 2)
    quest = app.scenes.top
    assert quest.retry == 1
    _to_questions(app, quest)
    assert quest.panel.q.id == q.id
    if q.type == "mcq":
        assert quest.panel.correct_display_index() != first_pos
    else:
        assert list(quest.panel.rows) != first_pos
    _answer_all(app, quest)
    assert quest.state == REWARD
    assert save.run(CH1)["answers"][q.id]["correct"] is False


def test_quest_exit_after_one_wrong_try_counts_question_wrong(app):
    """Leaving after a wrong 1st try (2nd try not used) never gives a fresh first try: the question is wrong."""
    save = app.session.save
    wm, quest = _open_l1(app)
    panel = quest.panel
    q = panel.q
    if q.type == "mcq":
        panel.choose(next(i for i in range(len(panel.display)) if i != panel.correct_display_index()))
    else:
        panel.submit_order(list(q.answer[1:]) + list(q.answer[:1]))
    assert not panel.done and panel.attempts == 1
    _thoat(app, quest, EXIT_SAVED_TEXT)
    assert save.run(CH1)["answers"][q.id] == {"correct": False, "attempts": 1, "hint_used": False}
    assert save.location_attempts(CH1, "l1_dai_la") == 1
    assert sum(it["question_id"] == q.id for it in save.review["items"]) == 1


def test_quest_exit_after_all_correct_keeps_fragment(app):
    """Every question already ended correct, then Esc before "Tiếp": the fragment is earned (rule 1)."""
    save = app.session.save
    wm, quest = _open_l1(app)
    n = len(quest.questions)
    for i in range(n):
        _answer_current(quest)
        if i < n - 1:
            run_frames(app, 1, [key(pygame.K_RETURN)])
    assert quest.state == QUESTION
    _thoat(app, quest, EXIT_PASSED_TEXT)
    run = save.run(CH1)
    assert "l1_dai_la" in run["completed_locations"] and quest.loc.fragment.id in run["fragments"]
    assert wm.attempted_ids() == [] and wm.nodes.by_id["l1_dai_la"].state == unlocks.COMPLETED


def test_closing_game_mid_quest_settles_attempt_on_reload(screen):
    """The answers are stashed locally after every try: closing the game mid-quest and starting again counts the
    attempt as failed (same as "Thoát"), so a revealed answer cannot be replayed as a first try."""
    storage = MemStorage()
    app = make_app(screen, storage=storage)
    wm, quest = _open_l1(app)
    q = quest.panel.q
    _fail_current(quest)
    assert app.session.save.run(CH1)["pending_attempt"]["answers"][q.id]["correct"] is False
    again = make_app(screen, storage=storage)  # the game was closed without leaving the quest
    save = again.session.save
    assert "pending_attempt" not in save.run(CH1)
    assert save.run(CH1)["answers"][q.id]["correct"] is False and save.location_attempts(CH1, "l1_dai_la") == 1
    assert sum(it["question_id"] == q.id for it in save.review["items"]) == 1
    again.open_chapter(CH1)
    run_frames(again, 2)
    assert again.scenes.top.attempted_ids() == ["l1_dai_la"]


def test_wrong_answer_enters_review_and_review_session(app):
    save = app.session.save
    app.open_chapter(CH1)
    run_frames(app, 2)
    wm = app.scenes.top
    wm.open_quest("l1_dai_la")
    run_frames(app, 2)
    quest = app.scenes.top
    for _ in range(200):
        if quest.state in (QUESTION, REWARD):
            break
        run_frames(app, 1, [key(pygame.K_RETURN)])
    panel = quest.panel
    qid = panel.q.id
    wrong = next(i for i in range(4) if i != panel.correct_display_index())
    panel.choose(wrong)
    assert not panel.done and panel.first_wrong
    panel.choose(panel.correct_display_index())
    assert panel.done and panel.answer_record == {"correct": True, "attempts": 2, "hint_used": False}
    while quest.state == QUESTION:
        if not quest.panel.done:
            _answer_current(quest)
        run_frames(app, 1, [key(pygame.K_RETURN)])
    assert any(it["question_id"] == qid for it in save.review["items"])
    run_frames(app, 1, [key(pygame.K_RETURN)])
    review = ReviewScene(app, CH1)
    app.scenes.push(review)
    run_frames(app, 2)
    assert review.panel is not None and review.panel.q.id == qid
    review.panel.choose(review.panel.correct_display_index())
    run_frames(app, 1, [key(pygame.K_RETURN)])
    assert review.finished
    item = next(it for it in save.review["items"] if it["question_id"] == qid)
    assert item["box"] == 2
