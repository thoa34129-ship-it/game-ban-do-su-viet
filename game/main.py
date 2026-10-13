"""Bản đồ Sử Việt – entry point (§B3.1, §B3.4, §B3.7).

One async frame loop with exactly one `await asyncio.sleep(0)` per frame; dt is capped at 0.05 s. Desktop:
cwd = this folder and a SCALED | RESIZABLE window. Web (pygbag): plain set_mode, pygbag scales the canvas.
Desktop-only debug env BANDO_MAX_FRAMES=<n> ends the loop after n frames (smoke runs).
"""

import asyncio
import os
import sys
from pathlib import Path

IS_WEB = sys.platform == "emscripten"
if not IS_WEB:
    _HERE = Path(__file__).resolve().parent
    os.chdir(_HERE)
    if str(_HERE) not in sys.path:
        sys.path.insert(0, str(_HERE))

import pygame  # noqa: E402

from core import config  # noqa: E402
from scenes import App  # noqa: E402


def max_frames():
    if IS_WEB:
        return 0
    try:
        return max(0, int(os.environ.get("BANDO_MAX_FRAMES", "0") or 0))
    except ValueError:
        return 0


def create_screen():
    if IS_WEB:
        return pygame.display.set_mode(config.SCREEN_SIZE)
    try:
        return pygame.display.set_mode(config.SCREEN_SIZE, pygame.SCALED | pygame.RESIZABLE)
    except pygame.error as exc:
        print("[display] SCALED unavailable:", exc)
        return pygame.display.set_mode(config.SCREEN_SIZE)


async def main():
    pygame.init()
    pygame.display.set_caption(config.TITLE)
    screen = create_screen()
    app = App(screen)
    app.start()
    clock = pygame.time.Clock()
    limit = max_frames()
    frames = 0
    while app.running:
        dt = min(clock.tick(config.FPS) / 1000.0, config.DT_CAP)
        app.step(dt, pygame.event.get())
        pygame.display.flip()
        frames += 1
        if limit and frames >= limit:
            app.running = False
        await asyncio.sleep(0)  # the only yield of the frame (§B3.1)
    app.shutdown()
    pygame.quit()


asyncio.run(main())
