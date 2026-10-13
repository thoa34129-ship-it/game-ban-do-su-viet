"""Render README screenshots and the web share image (og:image) headlessly.

Runs the real game scenes with dummy SDL drivers, an offline session and in-memory storage (never touches
~/.bando_vn), then writes:
    docs/screenshots/{world_map,quest_dialogue,quest_document,quest_events,timeline}.jpg   (1280x720)
    backend/static/img/og-image.jpg                                                        (1200x630)
These are our own renders, not Wikimedia Commons files.

Needs Pillow (python -m pip install -r game/tools/requirements-tools.txt).

Usage (from anywhere):
    python game/tools/make_screenshots.py
"""

import io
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
from PIL import Image  # noqa: E402

from core import config  # noqa: E402
from core.session import MODE_OFFLINE  # noqa: E402
from net.api import GameApi  # noqa: E402
from net.offline_client import OfflineApiClient  # noqa: E402
from scenes import App  # noqa: E402
from scenes.menu import MenuScene  # noqa: E402
from scenes.quest import DOCUMENTS, EVENTS, QuestScene  # noqa: E402
from scenes.timeline import TimelineScene  # noqa: E402
from ui import text, theme  # noqa: E402

SHOTS_DIR = REPO / "docs" / "screenshots"
OG_PATH = REPO / "backend" / "static" / "img" / "og-image.jpg"
OG_SIZE = (1200, 630)
DT = 1 / 60.0
SETTLE = 30  # frames: longer than the scene fade (core/scene_manager.FADE_S)
QUEST = ("ch2_nguyen_mong_3", "l2_bach_dang")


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


def frames(app, n):
    for _ in range(n):
        app.step(DT, [])


def to_pil(surf):
    return Image.frombytes("RGB", surf.get_size(), pygame.image.tobytes(surf, "RGB"))


def save_jpeg(img, path, quality):
    path.parent.mkdir(parents=True, exist_ok=True)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=quality, optimize=True)
    path.write_bytes(buf.getvalue())
    print("%s (%d bytes)" % (path.relative_to(REPO).as_posix(), len(buf.getvalue())))


def boot(screen):
    app = App(screen, storage=MemoryStorage(), api=GameApi(OfflineApiClient()), is_web=False)
    app.settings["tutorial_seen"] = True  # the "Cách chơi" overlay would cover the map screenshot
    app.start()
    for _ in range(120):
        frames(app, 1)
        if app.session is not None and isinstance(app.scenes.top, MenuScene):
            break
    if app.session is None or app.session.mode != MODE_OFFLINE:
        raise SystemExit("game did not reach the menu")
    return app


def og_image(map_surf):
    w, h = OG_SIZE
    # Only the map: skip the HUD bar at the top and the interaction prompt at the bottom.
    map_surf = map_surf.subsurface(pygame.Rect(0, 70, map_surf.get_width(), map_surf.get_height() - 130))
    sw, sh = map_surf.get_size()
    scale = max(w / sw, h / sh)
    scaled = pygame.transform.smoothscale(map_surf, (round(sw * scale), round(sh * scale)))
    canvas = pygame.Surface(OG_SIZE)
    canvas.blit(scaled, ((w - scaled.get_width()) // 2, (h - scaled.get_height()) // 2))
    band = pygame.Surface((w, 170), pygame.SRCALPHA)
    band.fill(theme.BG_IMAGE_OVERLAY)
    canvas.blit(band, (0, h - 170))
    text.draw(canvas, config.TITLE, (48, h - 150), theme.FONT_HUGE, theme.ACCENT, "bold")
    text.draw(canvas, config.SUBTITLE, (52, h - 66), theme.FONT_BODY, theme.TEXT)
    return canvas


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    pygame.init()
    screen = pygame.display.set_mode(config.SCREEN_SIZE)
    app = boot(screen)
    shots = {}

    app.open_chapter("ch1_bach_dang_938")
    frames(app, SETTLE)
    shots["world_map"] = screen.copy()

    cid, lid = QUEST
    app.session.save.ensure_run(cid)
    app.chapter_id = cid
    quest = QuestScene(app, cid, lid)
    app.scenes.reset(MenuScene(app), quest)
    frames(app, SETTLE)  # let the 0.25 s scene fade finish
    quest.typed = float(len(quest._line_text()))
    frames(app, 2)
    shots["quest_dialogue"] = screen.copy()
    quest._goto(DOCUMENTS)
    frames(app, 3)
    shots["quest_document"] = screen.copy()
    quest._goto(EVENTS)
    frames(app, 3)
    shots["quest_events"] = screen.copy()

    app.session.save.ensure_run("ch1_bach_dang_938")
    app.chapter_id = "ch1_bach_dang_938"
    app.scenes.reset(MenuScene(app), TimelineScene(app, "ch1_bach_dang_938"))
    frames(app, SETTLE)
    shots["timeline"] = screen.copy()

    for name, surf in shots.items():
        save_jpeg(to_pil(surf), SHOTS_DIR / (name + ".jpg"), 80)
    save_jpeg(to_pil(og_image(shots["world_map"])), OG_PATH, 85)
    pygame.quit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
