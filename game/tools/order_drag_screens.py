"""Screenshots of the order-question drag (QuestionPanel) for visual review.

Runs the real quest / review scenes headlessly (dummy SDL drivers, offline session, in-memory storage) and drives
them through App.step with real pygame mouse / key events, so core.input.InputMap is exercised too. Writes PNGs to
.agents/tasks/drag-screens/:
    before.png               q2_van_kiep_thu_tu, row 1 selected, mouse hovering row 2 (grip + hover highlight)
    mid-drag.png             row 1 lifted with shadow, placeholder open, a neighbour mid-slide
    after-drop.png           released, rows settled, badges renumbered
    keyboard-swap.png        Tab + Down: two rows crossing mid-animation
    xuong-giang-mid-drag.png q3_xuong_giang_thu_tu (5 rows) mid-drag
    review-mid-drag.png      review panel (700 px, two-line rows) mid-drag

Usage (from anywhere):
    python game/tools/order_drag_screens.py
"""

import os
import sys
from pathlib import Path

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

GAME = Path(__file__).resolve().parent.parent
REPO = GAME.parent
os.chdir(GAME)
if str(GAME) not in sys.path:
    sys.path.insert(0, str(GAME))

import pygame  # noqa: E402

from core import config  # noqa: E402
from core.session import MODE_OFFLINE  # noqa: E402
from logic import review as review_logic  # noqa: E402
from net.api import GameApi  # noqa: E402
from net.offline_client import OfflineApiClient  # noqa: E402
from scenes import App  # noqa: E402
from scenes.menu import MenuScene  # noqa: E402
from scenes.quest import QUESTION, QuestScene  # noqa: E402
from scenes.review import ReviewScene  # noqa: E402

OUT_DIR = REPO / ".agents" / "tasks" / "drag-screens"
DT = 1 / 60.0
SETTLE = 30  # frames: longer than the scene fade (core/scene_manager.FADE_S)


class MemoryStorage:
    """Throw-away key/value storage so the tool never writes the player's save."""

    def __init__(self):
        self.data = {}

    def get(self, key):
        return self.data.get(key, "")

    def set(self, key, value):
        self.data[key] = value
        return True

    def remove(self, key):
        self.data.pop(key, None)
        return True


def frames(app, n, events=()):
    for _ in range(n):
        app.step(DT, list(events))


def motion(pos, pressed):
    return pygame.event.Event(pygame.MOUSEMOTION, pos=pos, rel=(0, 0), buttons=(1, 0, 0) if pressed else (0, 0, 0),
                              touch=False)


def button(kind, pos):
    return pygame.event.Event(kind, pos=pos, button=1, touch=False)


def key(k):
    return [pygame.event.Event(pygame.KEYDOWN, key=k, mod=0, unicode="", scancode=0),
            pygame.event.Event(pygame.KEYUP, key=k, mod=0, unicode="", scancode=0)]


def boot(screen):
    app = App(screen, storage=MemoryStorage(), api=GameApi(OfflineApiClient()), is_web=False)
    app.settings["tutorial_seen"] = True
    app.start()
    for _ in range(120):
        frames(app, 1)
        if app.session is not None and isinstance(app.scenes.top, MenuScene):
            break
    if app.session is None or app.session.mode != MODE_OFFLINE:
        raise SystemExit("game did not reach the menu")
    return app


def open_order(app, cid, lid, qid):
    app.session.save.ensure_run(cid)
    app.chapter_id = cid
    quest = QuestScene(app, cid, lid)
    app.scenes.reset(MenuScene(app), quest)
    frames(app, SETTLE)
    quest.qi = [q.id for q in quest.questions].index(qid)
    quest._goto(QUESTION)
    frames(app, 3)
    panel = quest.panel
    if panel is None or panel.q.id != qid:
        raise SystemExit("question %s not shown" % qid)
    return panel


def drag_until_mid(app, panel, slot, dy_total, step_px):
    """Press row `slot`, move `step_px` per frame; return (pointer pos, moved px) at the first frame where the row
    is lifted and another row is mid-slide."""
    x, y0 = panel._display_rect(panel.rows[slot]).center
    frames(app, 1, [motion((x, y0), False), button(pygame.MOUSEBUTTONDOWN, (x, y0))])
    dy = 0
    while dy < dy_total:
        dy = min(dy_total, dy + step_px)
        frames(app, 1, [motion((x, y0 + dy), True)])
        if panel.drag is None:
            continue
        for s, orig in enumerate(panel.rows):
            sliding = 2 < abs(panel.row_y[orig] - panel.slot_y(s)) < panel.pitch - 2
            visible = abs(panel.row_y[orig] - panel.drag_y) >= 20      # not hidden under the lifted row
            gap = abs(panel.drag_y - panel.slot_y(panel.rows.index(panel.drag))) >= 20   # placeholder shows
            if orig != panel.drag and sliding and visible and gap:
                return (x, y0), dy
    raise SystemExit("no mid-slide frame for %s" % panel.q.id)


def shoot(screen, panel, name):
    path = OUT_DIR / name
    pygame.image.save(screen, str(path))
    print("%s rows=%s drag=%s animating=%s" % (path.relative_to(REPO).as_posix(), panel.rows, panel.drag,
                                               panel.animating))


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    pygame.init()
    assert pygame.image.get_extended(), "PNG saving needs pygame built with SDL_image"
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    screen = pygame.display.set_mode(config.SCREEN_SIZE)
    app = boot(screen)

    # 1-3: Vạn Kiếp, 3 rows
    panel = open_order(app, "ch2_nguyen_mong_3", "l2_van_kiep", "q2_van_kiep_thu_tu")
    # hover row 2 (row 1 is the keyboard-selected one, so the hover style is visible on its own)
    frames(app, 2, [motion(panel._display_rect(panel.rows[1]).center, False)])
    assert panel.hover == panel.rows[1]
    shoot(screen, panel, "before.png")

    (x, y0), dy = drag_until_mid(app, panel, 0, 90, 6)
    shoot(screen, panel, "mid-drag.png")
    while dy < 90:
        dy = min(90, dy + 6)
        frames(app, 1, [motion((x, y0 + dy), True)])
    frames(app, 1, [button(pygame.MOUSEBUTTONUP, (x, y0 + dy))])
    frames(app, 40)
    assert not panel.animating and panel.drag is None
    shoot(screen, panel, "after-drop.png")

    frames(app, 1, key(pygame.K_TAB))
    if panel.selected == len(panel.rows) - 1:
        frames(app, 1, key(pygame.K_TAB))
    frames(app, 1, key(pygame.K_DOWN))   # one eased step: both rows visible while they cross
    assert panel.animating
    shoot(screen, panel, "keyboard-swap.png")

    # 4: Xương Giang, 5 rows
    panel = open_order(app, "ch3_lam_son", "l3_xuong_giang", "q3_xuong_giang_thu_tu")
    drag_until_mid(app, panel, 0, 3 * panel.pitch, 8)
    shoot(screen, panel, "xuong-giang-mid-drag.png")
    frames(app, 1, [button(pygame.MOUSEBUTTONUP, (0, 0))])

    # 5: review panel (700 px wide)
    save = app.session.save
    save.set_review(review_logic.record_quest_wrong(save.review, "q1_bach_dang_thu_tu"))
    review = ReviewScene(app, "ch1_bach_dang_938")
    app.scenes.reset(MenuScene(app), review)
    frames(app, SETTLE)
    panel = review.panel
    if panel is None or panel.q.id != "q1_bach_dang_thu_tu":
        raise SystemExit("review did not open q1_bach_dang_thu_tu")
    drag_until_mid(app, panel, 0, 90, 6)
    shoot(screen, panel, "review-mid-drag.png")

    pygame.quit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
