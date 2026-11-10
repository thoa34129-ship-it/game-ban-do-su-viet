"""Scenes package and the App context shared by every scene.

App owns the input map, the scene stack, the toasts, the storage, the sound manager and settings, the
GameSession (after boot) and the pre-rendered world. App.step(dt, events) runs one frame and never blocks.
"""

import json

from core import config
from core import input as inp
from core.scene_manager import SceneManager
from core.storage import create_storage
from ui import theme
from ui.widgets import Toasts

SETTINGS_KEY = "settings"
DEFAULT_SETTINGS = {"sfx_on": True, "volume": 0.8, "tutorial_seen": False}
MAP_NOTE = "Bản đồ minh họa, tỷ lệ gần đúng; Hoàng Sa và Trường Sa là lãnh thổ Việt Nam."


def load_settings(storage):
    out = dict(DEFAULT_SETTINGS)
    try:
        raw = storage.get(SETTINGS_KEY)
        data = json.loads(raw) if raw else {}
        if isinstance(data, dict):
            if isinstance(data.get("sfx_on"), bool):
                out["sfx_on"] = data["sfx_on"]
            if isinstance(data.get("tutorial_seen"), bool):
                out["tutorial_seen"] = data["tutorial_seen"]  # "Cách chơi" overlay already shown once
            if isinstance(data.get("volume"), (int, float)):
                out["volume"] = max(0.0, min(1.0, float(data["volume"])))
    except (ValueError, TypeError):
        pass
    return out


def draw_background(surf):
    """Shared scene background: dark navy with a faint grid like an old survey map."""
    import pygame

    surf.fill(theme.BG)
    w, h = surf.get_size()
    for x in range(0, w, 64):
        pygame.draw.line(surf, theme.BG_DEEP, (x, 0), (x, h), 1)
    for y in range(0, h, 64):
        pygame.draw.line(surf, theme.BG_DEEP, (0, y), (w, y), 1)


def draw_header(surf, title, subtitle=None, app=None):
    from ui import text
    from ui.widgets import draw_badge, draw_icon

    text.draw(surf, title, (40, 24), theme.FONT_TITLE, theme.ACCENT, "bold")
    if subtitle:
        text.draw(surf, subtitle, (42, 74), theme.FONT_BODY, theme.TEXT_MUTED)
    if app is not None and app.session is not None:
        rect = draw_badge(surf, app.session.badge, (surf.get_width() - 24, 24))
        if app.session.save.show_unsynced:
            draw_icon(surf, "unsynced", (rect.left - 128, rect.centery), 20, theme.DANGER_TEXT)
            text.draw(surf, "Chưa đồng bộ", (rect.left - 112, rect.centery), theme.FONT_SMALL, theme.DANGER_TEXT,
                      anchor="midleft")


class App:
    def __init__(self, screen, storage=None, api=None, is_web=config.IS_WEB):
        self.screen = screen
        self.size = screen.get_size()
        self.is_web = is_web
        self.input = inp.InputMap(config.SCREEN_SIZE)
        self.scenes = SceneManager()
        self.toasts = Toasts()
        self.storage = storage if storage is not None else create_storage(on_error=self.toast)
        self.api = api                 # GameApi; created by the Boot scene when None
        self.sound = None              # SoundManager; created by the Boot scene
        self.settings = load_settings(self.storage)
        self.session = None
        self.flow = None
        self.map_geo = None
        self.chapter_id = None
        self.last_chapter = None
        self.running = True
        self.time = 0.0
        self._world = None

    # ------------------------------------------------------------------ services

    def toast(self, message):
        self.toasts.push(message)

    def play(self, name, volume=1.0):
        if self.sound is not None:
            self.sound.play(name, volume)

    def apply_settings(self):
        if self.sound is not None:
            self.sound.set_muted(not self.settings["sfx_on"])
            self.sound.set_volume(self.settings["volume"])

    def save_settings(self):
        self.apply_settings()
        self.storage.set(SETTINGS_KEY, json.dumps(self.settings, ensure_ascii=True))

    def world(self):
        if self._world is None:
            from world.map_renderer import get_world

            if self.map_geo is None:
                from content import loader

                self.map_geo = loader.load_map(config.MAP_PATH)
            self._world = get_world(self.map_geo)
        return self._world

    def navigate(self, path):
        """Open a site page in the top window (web only; login/register/logout)."""
        if not self.is_web:
            return False
        try:
            from net import js

            return js.call("navigate", path) == "1"
        except Exception as exc:
            print("[nav] failed:", exc)
            return False

    @property
    def images(self):
        """Lazy ImageLibrary of the Commons images (assets/data/images.json)."""
        from core import images

        return images.get_library()

    @property
    def content(self):
        return self.session.content if self.session else None

    @property
    def save(self):
        return self.session.save if self.session else None

    def track(self, name, chapter_id=None, payload=None):
        if self.session is not None:
            self.session.analytics.track(name, chapter_id, payload)

    # ------------------------------------------------------------------ navigation

    def start(self):
        from scenes.boot import BootScene

        self.scenes.reset(BootScene(self))
        self.scenes.apply()

    def go_menu(self):
        from scenes.menu import MenuScene

        self.chapter_id = None
        self.scenes.reset(MenuScene(self))

    def open_chapter(self, chapter_id, brief=False):
        """Menu at the bottom, the chapter's world map on top. brief=True (the UI entry points: Chọn chương,
        "Chơi tiếp", "Chương tiếp theo"): the first visit shows the "Nhiệm vụ" briefing."""
        from scenes.menu import MenuScene
        from scenes.world_map import WorldMapScene

        self.chapter_id = chapter_id
        self.last_chapter = chapter_id
        self.scenes.reset(MenuScene(self), WorldMapScene(self, chapter_id, brief=brief))

    # ------------------------------------------------------------------ frame

    def _drain_toasts(self, source):
        while source:
            self.toasts.push(source.pop(0))

    def step(self, dt, events):
        for e in events:
            ev = self.input.process(e)
            if ev is None:
                continue
            if ev.kind == inp.QUIT:
                self.running = False
                continue
            self.scenes.handle_event(ev)
        self.time += dt
        if self.session is not None:
            self.session.update(dt)
            self._drain_toasts(self.session.toasts)
        elif self.flow is not None:
            self._drain_toasts(self.flow.toasts)
        top = self.scenes.top
        if self.session is not None and top is not None and self.chapter_id and top.counts_active_time():
            self.session.save.add_active_time(self.chapter_id, dt)
        self.scenes.update(dt)
        self.toasts.update(dt)
        self.screen.fill(theme.BG)
        self.scenes.draw(self.screen)
        self.toasts.draw(self.screen)

    def shutdown(self):
        if self.session is not None:
            try:
                if self.chapter_id:
                    self.session.save.on_trigger(self.chapter_id)
                else:
                    self.session.save.write()
            except Exception as exc:
                print("[save] final write failed:", exc)
