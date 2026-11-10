"""Screenshots of the world-map characters (ui/sprites.py, world/npcs.py) for visual review.

Runs the real world map headlessly (dummy SDL drivers, offline session, in-memory storage, no save writes) and writes
PNGs to .agents/tasks/sprites-screens/:
    world_ch1.png .. world_ch3.png   each chapter's map after 30 frames of a fresh run (1280x720, HUD included)
    world_ch1_states.png             ch1 with one node completed and one attempted (draw only, the save is untouched),
                                     the player next to an available node: player and NPC face each other
    world_ch1_zoom.png .. ch3        2x crop around all the nodes of the chapter (map, nodes, NPCs, labels; no HUD)
    player_sheet.png                 rows = down/left/right/up, columns = walk 0-3 + idle 0-3 at 3x, plus 1x strips
    npc_sheet.png                    every NPC: portrait, sprite down/left/right/up at 3x, 1x, locked silhouette
It also prints the cold render time per sprite frame and the average WorldMapScene.draw time over 120 frames.

Usage (from anywhere):
    python game/tools/sprite_screens.py
"""

import os
import sys
import time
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
from logic import unlocks  # noqa: E402
from logic.geo import nearest_land  # noqa: E402
from net.api import GameApi  # noqa: E402
from net.offline_client import OfflineApiClient  # noqa: E402
from scenes import App  # noqa: E402
from scenes.menu import MenuScene  # noqa: E402
from scenes.world_map import WorldMapScene  # noqa: E402
from ui import npc_portrait, sprites, text, theme  # noqa: E402
from world.camera import Camera  # noqa: E402

OUT_DIR = REPO / ".agents" / "tasks" / "sprites-screens"
DT = 1 / 60.0
SETTLE = 30
CHAPTERS = ("ch1_bach_dang_938", "ch2_nguyen_mong_3", "ch3_lam_son")
SHEET_BG = (88, 116, 84)
ZOOM_MARGIN = 120
ZOOM_MAX_W = 2400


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


def save(surf, name):
    path = OUT_DIR / name
    pygame.image.save(surf, str(path))
    print("%s %dx%d" % (path.relative_to(REPO).as_posix(), surf.get_width(), surf.get_height()))


def open_map(screen, cid):
    app = boot(screen)
    app.open_chapter(cid)
    frames(app, SETTLE)
    wm = app.scenes.top
    if not isinstance(wm, WorldMapScene):
        raise SystemExit("world map %s not shown" % cid)
    return app, wm


def draw_world_only(wm, surf, camera, t):
    """WorldMapScene.draw without the HUD, on any surface/camera (for zoomed crops)."""
    surf.blit(wm.world.surface, (0, 0), camera.rect)
    wm.nodes.draw(surf, camera, t, None, labels=False)
    wm.npcs.draw(surf, camera, t, split_y=wm.player.y, front=False)
    wm.player.draw(surf, camera)
    wm.npcs.draw(surf, camera, t, split_y=wm.player.y, front=True)
    wm.nodes.draw_labels(surf, camera, None)


def zoom(wm, name):
    rects = [s.rect for s in wm.npcs.spots] + [wm.nodes.label_rect(n) for n in wm.nodes.nodes]
    box = rects[0].unionall(rects[1:]).inflate(2 * ZOOM_MARGIN, 2 * ZOOM_MARGIN)
    box = box.clip(pygame.Rect(0, 0, wm.world.size[0], wm.world.size[1]))
    cam = Camera(box.w, box.h, wm.world.size[0], wm.world.size[1])
    cam.x, cam.y = float(box.x), float(box.y)
    surf = pygame.Surface(box.size)
    draw_world_only(wm, surf, cam, wm.app.time)
    k = max(1, min(2, ZOOM_MAX_W // max(1, box.w)))
    save(pygame.transform.scale(surf, (box.w * k, box.h * k)), name)


def world_shots(screen):
    for i, cid in enumerate(CHAPTERS, 1):
        app, wm = open_map(screen, cid)
        save(screen, "world_ch%d.png" % i)
        zoom(wm, "world_ch%d_zoom.png" % i)
        if i == 1:
            t0 = time.perf_counter()
            for _ in range(120):
                wm.draw(screen)
            print("WorldMapScene.draw avg %.2f ms over 120 frames" % ((time.perf_counter() - t0) * 1000 / 120))


def states_shot(screen):
    app, wm = open_map(screen, CHAPTERS[0])
    ids = [n.id for n in wm.nodes.nodes]
    available = [n.id for n in wm.nodes.nodes if n.state == unlocks.AVAILABLE]
    done = available[0]
    attempted = [i for i in unlocks.location_states(wm.chapter, [done]).items() if i[1] == unlocks.AVAILABLE]
    attempted_id = attempted[0][0] if attempted else ids[1]
    wm.nodes.set_states([done], attempted_ids=[attempted_id])
    target = next((n for n in wm.nodes.nodes if n.state == unlocks.AVAILABLE), wm.nodes.by_id[attempted_id])
    fx, fy = wm.npcs.spot(target.id)
    side = 1 if target.pos[0] > fx else -1          # the player stands between the NPC and its node
    want = (fx + side * 30, min(fy, target.pos[1] + 30))   # inside INTERACT_RADIUS of the node
    p = nearest_land(wm.world.mask, want[0], want[1], 6) or want
    wm.player.place(p)
    wm.camera.snap(p)
    wm.update(DT)   # prompt node, NPC / player facing (no movement, no save change)
    wm.camera.snap(p)
    wm.draw(screen)
    print("states: completed=%s attempted=%s player by %s, player faces %s, npc faces %s"
          % (done, attempted_id, target.id, wm.player.direction, wm.npcs.by_id[target.id].facing))
    save(screen, "world_ch1_states.png")
    box = pygame.Rect(0, 0, 360, 240)
    box.center = (int(fx - wm.camera.rect.x - 10), int(fy - wm.camera.rect.y - 20))
    crop = screen.subsurface(box.clip(screen.get_rect())).copy()
    save(pygame.transform.scale(crop, (crop.get_width() * 3, crop.get_height() * 3)), "world_ch1_node_closeup.png")


def label(surf, s, pos, size=None, color=theme.TEXT):
    text.draw_outlined(surf, s, pos, size or theme.FONT_SMALL, color, theme.MAP_LABEL_OUTLINE, "bold",
                       anchor="topleft", width=1)


def player_sheet():
    S = 3
    fw, fh = sprites.FRAME_W * S, sprites.FRAME_H * S
    left = 90
    cols = sprites.WALK_FRAMES + sprites.IDLE_FRAMES
    strip_h = (sprites.FRAME_H + 8) * 4 + 40
    sheet = pygame.Surface((left + cols * (fw + 6) + 20, 40 + 4 * (fh + 8) + strip_h))
    sheet.fill(SHEET_BG)
    for c in range(cols):
        name = ("walk %d" % c) if c < sprites.WALK_FRAMES else ("idle %d" % (c - sprites.WALK_FRAMES))
        label(sheet, name, (left + c * (fw + 6) + 20, 10))
    for r, d in enumerate(sprites.DIRECTIONS):
        y = 40 + r * (fh + 8)
        label(sheet, d, (10, y + fh // 2 - 10))
        for c in range(cols):
            pose, i = ("walk", c) if c < sprites.WALK_FRAMES else ("idle", c - sprites.WALK_FRAMES)
            sheet.blit(sprites.frame(sprites.PLAYER_KEY, d, pose, i, S), (left + c * (fw + 6), y))
    y0 = 40 + 4 * (fh + 8) + 10
    label(sheet, "1x (map scale)", (10, y0))
    for r, d in enumerate(sprites.DIRECTIONS):
        y = y0 + 30 + r * (sprites.FRAME_H + 8)
        for c in range(cols):
            pose, i = ("walk", c) if c < sprites.WALK_FRAMES else ("idle", c - sprites.WALK_FRAMES)
            sheet.blit(sprites.frame(sprites.PLAYER_KEY, d, pose, i), (left + c * (sprites.FRAME_W + 10), y))
    save(sheet, "player_sheet.png")


def npc_sheet(content):
    S = 3
    fw, fh = sprites.FRAME_W * S, sprites.FRAME_H * S
    npcs = [loc.npc for ch in content.chapters for loc in ch.locations]
    row_h = fh + 34
    col_w = 80 + 4 * (fw + 4) + sprites.FRAME_W + 16 + fw + 20
    per_col = (len(npcs) + 1) // 2
    sheet = pygame.Surface((2 * col_w, per_col * row_h + 10))
    sheet.fill(SHEET_BG)
    for n, npc in enumerate(npcs):
        x0, y0 = (n // per_col) * col_w + 6, (n % per_col) * row_h + 6
        key = sprites.npc_key(npc)
        por = npc_portrait.portrait(npc, (76, 96))
        if por is not None:
            sheet.blit(por, (x0, y0 + 18))
        x = x0 + 80
        for d in sprites.DIRECTIONS:
            sheet.blit(sprites.frame(key, d, "idle", 0, S), (x, y0 + 18))
            x += fw + 4
        sheet.blit(sprites.frame(key, "down", "idle", 0), (x + 4, y0 + 18 + fh - sprites.FRAME_H))
        x += sprites.FRAME_W + 16
        sheet.blit(sprites.silhouette(key, S), (x, y0 + 18))
        label(sheet, "%s - %s" % (npc.name, npc.title), (x0, y0))
    save(sheet, "npc_sheet.png")


def cold_render_ms(content):
    keys = [sprites.PLAYER_KEY] + [sprites.npc_key(loc.npc) for ch in content.chapters for loc in ch.locations]
    sprites.clear_cache()
    t0 = time.perf_counter()
    n = 0
    for k in keys:
        for d in sprites.DIRECTIONS:
            for p in sprites.POSES:
                for i in range(4):
                    sprites.frame(k, d, p, i)
                    n += 1
    print("cold render %.2f ms per frame (%d frames, last_error=%r)"
          % ((time.perf_counter() - t0) * 1000 / n, n, sprites.last_error))
    sprites.clear_cache()


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    pygame.init()
    assert pygame.image.get_extended(), "PNG saving needs pygame built with SDL_image"
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    screen = pygame.display.set_mode(config.SCREEN_SIZE)
    app = boot(screen)
    content = app.session.content
    cold_render_ms(content)
    world_shots(screen)
    states_shot(screen)
    player_sheet()
    npc_sheet(content)
    pygame.quit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
