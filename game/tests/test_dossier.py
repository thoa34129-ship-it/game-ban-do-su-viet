"""Hồ sơ điều tra (scenes/dossier.py): key J / HUD button, the four tabs, scrolling (wheel, touch drag), the
"Nguồn" overlay of an event, and the first-visit "Nhiệm vụ" briefing persisted in the save."""

import pygame
import pytest

from core import input as inp
from fakes import MemStorage
from logic import unlocks
from scenes.dossier import (AREA, TAB_NAMES, BriefingScene, DossierScene, collected_fragments, discovered_events,
                            location_rows)
from scenes.menu import MenuScene
from scenes.sources import SourcesScene
from scenes.tutorial import TutorialScene
from scenes.world_map import WorldMapScene
from test_scene_smoke import click, key, make_app, run_frames

CH1 = "ch1_bach_dang_938"
CH2 = "ch2_nguyen_mong_3"
CH3 = "ch3_lam_son"


@pytest.fixture(scope="module")
def screen():
    pygame.init()
    return pygame.display.set_mode((1280, 720))


@pytest.fixture()
def app(screen):
    return make_app(screen)


def _answers(loc):
    return {q: {"correct": True, "attempts": 1, "hint_used": False} for q in loc.question_ids}


def _complete_all(app, cid):
    save = app.session.save
    save.ensure_run(cid)
    for loc in app.session.content.chapter(cid).locations:
        save.complete_location(cid, loc.id, _answers(loc))


def _open_map(app, cid):
    app.open_chapter(cid)
    run_frames(app, 3)
    wm = app.scenes.top
    assert isinstance(wm, WorldMapScene)
    return wm


def _finger(kind, x, y):
    return pygame.event.Event(kind, x=x / 1280.0, y=y / 720.0, dx=0.0, dy=0.0, finger_id=0, touch_id=0,
                              pressure=1.0)


def test_j_key_maps_only_to_dossier():
    assert inp.KEY_ACTIONS[pygame.K_j] == ("dossier",)
    assert [k for k, acts in inp.KEY_ACTIONS.items() if "dossier" in acts] == [pygame.K_j]


def test_j_and_hud_button_open_and_close(app):
    wm = _open_map(app, CH1)
    run_frames(app, 1, [key(pygame.K_j)])
    run_frames(app, 1)
    assert isinstance(app.scenes.top, DossierScene)
    run_frames(app, 1, [key(pygame.K_ESCAPE)])
    run_frames(app, 1)
    assert app.scenes.top is wm
    run_frames(app, 1, [key(pygame.K_j)])
    run_frames(app, 1)
    assert isinstance(app.scenes.top, DossierScene)
    run_frames(app, 1, [key(pygame.K_j)])   # J closes it again
    run_frames(app, 1)
    assert app.scenes.top is wm
    run_frames(app, 1, [click(wm.btn_dossier.rect.center)])
    run_frames(app, 1)
    assert isinstance(app.scenes.top, DossierScene)
    assert not app.scenes.top.counts_active_time()


def test_pure_helpers(content):
    ch = content.chapter(CH1)
    rows = location_rows(ch, ["l1_dai_la"], ["l1_ai_chau"])
    states = [state for _loc, state, _missing in rows]
    assert states == [unlocks.COMPLETED, unlocks.ATTEMPTED, unlocks.LOCKED, unlocks.LOCKED, unlocks.LOCKED]
    assert rows[2][2] == [ch.location_by_id["l1_ai_chau"].name]
    events = discovered_events(ch, ["l1_dai_la"], ["l1_ai_chau"])
    assert [e.revealed_by_location_id for e in events].count("l1_dai_la") == 3
    assert [e.revealed_by_location_id for e in events].count("l1_ai_chau") == 1
    assert len(events) == 4
    assert [frag.id for _loc, frag in collected_fragments(ch, ["f1_dai_la"])] == ["f1_dai_la"]


@pytest.mark.parametrize("cid", [CH1, CH2, CH3])
def test_mission_tab_shows_intro(app, cid):
    scene = DossierScene(app, cid, [], [], [])
    assert scene.tab == "mission"
    chapter = app.session.content.chapter(cid)
    assert any(chapter.intro in row.texts for row in scene.rows)


def test_events_tab_scrolls_with_wheel_and_touch_drag(app):
    _complete_all(app, CH2)
    wm = _open_map(app, CH2)
    scene = DossierScene(app, CH2, wm.completed_ids(), wm.attempted_ids(), wm.fragment_ids(), tab="events")
    app.scenes.push(scene)
    run_frames(app, 2)
    assert len(scene.row_buttons) == 10
    assert scene.tab_buttons[3].label == "4. Sự kiện (10/10)"
    assert scene.scroller.max_scroll() > 0
    run_frames(app, 1, [[pygame.event.Event(pygame.MOUSEWHEEL, x=0, y=-1, flipped=False, touch=False)]])
    assert scene.scroller.scroll == 40
    scene.scroller.scroll = 0
    run_frames(app, 1)
    btn = scene.row_buttons[0]
    assert AREA.contains(btn.rect)
    x, y = btn.rect.center
    run_frames(app, 4, [[_finger(pygame.FINGERDOWN, x, y)], [_finger(pygame.FINGERMOTION, x, y - 60)],
                        [_finger(pygame.FINGERMOTION, x, y - 120)], [_finger(pygame.FINGERUP, x, y - 120)]])
    run_frames(app, 1)
    assert app.scenes.top is scene        # the drag started on "Nguồn" but never opened it
    assert scene.scroller.scroll == 120


def test_tab_focus_opens_event_sources(app):
    _complete_all(app, CH2)
    wm = _open_map(app, CH2)
    run_frames(app, 1, [key(pygame.K_j)])
    run_frames(app, 1)
    scene = app.scenes.top
    assert isinstance(scene, DossierScene)
    run_frames(app, 1, [key(pygame.K_4)])
    assert scene.tab == "events"
    run_frames(app, 1, [key(pygame.K_TAB)])
    assert scene.focus.focused is scene.row_buttons[0]
    run_frames(app, 1, [key(pygame.K_RETURN)])
    run_frames(app, 1)
    top = app.scenes.top
    assert isinstance(top, SourcesScene)
    ev = discovered_events(wm.chapter, wm.completed_ids(), [])[0]
    lines = [b[0] for b in top.blocks]
    for ref in ev.sources:
        assert "Vị trí: %s" % ref.locator in lines
    run_frames(app, 1, [key(pygame.K_ESCAPE)])
    run_frames(app, 1)
    assert app.scenes.top is scene


def test_briefing_first_open_only_and_persisted(screen):
    storage = MemStorage()
    app = make_app(screen, storage=storage)
    app.open_chapter(CH1, brief=True)
    run_frames(app, 3)
    assert isinstance(app.scenes.top, BriefingScene)
    run_frames(app, 1, [key(pygame.K_RETURN)])
    run_frames(app, 1)
    assert isinstance(app.scenes.top, WorldMapScene)
    assert CH1 in app.session.save.data["briefed_chapters"]

    again = make_app(screen, storage=storage)
    assert CH1 in again.session.save.data["briefed_chapters"]
    again.open_chapter(CH1, brief=True)
    run_frames(again, 3)
    assert isinstance(again.scenes.top, WorldMapScene)
    again.open_chapter(CH2)                          # tools / tests: no briefing without brief=True
    run_frames(again, 3)
    assert isinstance(again.scenes.top, WorldMapScene)


def test_briefing_then_tutorial_when_never_seen(screen):
    app = make_app(screen, tutorial_seen=False)
    app.open_chapter(CH1, brief=True)
    run_frames(app, 3)
    assert isinstance(app.scenes.top, BriefingScene)
    run_frames(app, 1, [click(app.scenes.top.btn_accept.rect.center)])
    run_frames(app, 1)
    assert isinstance(app.scenes.top, TutorialScene)


def test_no_briefing_for_a_chapter_with_progress(app):
    save = app.session.save
    save.ensure_run(CH1)
    loc = app.session.content.chapter(CH1).location_by_id["l1_dai_la"]
    save.complete_location(CH1, loc.id, _answers(loc))
    app.open_chapter(CH1, brief=True)
    run_frames(app, 3)
    assert isinstance(app.scenes.top, WorldMapScene)


def test_menu_continue_shows_briefing(app):
    menu = app.scenes.top
    assert isinstance(menu, MenuScene)
    menu._continue()
    run_frames(app, 3)
    assert isinstance(app.scenes.top, BriefingScene)


@pytest.mark.parametrize("cid", [CH1, CH2, CH3])
@pytest.mark.parametrize("full", [False, True])
def test_every_tab_draws(app, cid, full):
    if full:
        _complete_all(app, cid)
    chapter = app.session.content.chapter(cid)
    completed = [loc.id for loc in chapter.locations] if full else []
    frags = [loc.fragment.id for loc in chapter.locations] if full else []
    scene = DossierScene(app, cid, completed, [], frags)
    app.chapter_id = cid
    app.scenes.reset(MenuScene(app), scene)
    run_frames(app, 2)
    surf = pygame.Surface((1280, 720))
    for name in TAB_NAMES:
        scene.select_tab(name)
        scene.update(0.0)
        scene.draw(surf)
        assert scene.rows
        assert len(scene.row_buttons) == (len(chapter.events) if full and name == "events" else 0)
