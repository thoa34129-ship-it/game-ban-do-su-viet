"""Main menu (FR-2.2, §B11.7): Chơi tiếp, Chọn chương, Ôn tập, Thống kê, Bảng xếp hạng, Âm thanh bật/tắt,
Nguồn tham khảo (scenes/sources.py), Cài đặt, plus (web only) Đăng nhập / Đăng ký in guest mode or Đăng xuất in account mode. The header shows the
mode badge and the login status line."""

import pygame

from core import config
from core.scene import Scene
from core.session import MODE_ACCOUNT
from logic import unlocks
from scenes import draw_background
from ui import text, theme
from ui.widgets import Button, FocusGroup, draw_badge, draw_icon

LOGIN_PATH = "/login?next=/play"
REGISTER_PATH = "/register?next=/play"
LOGOUT_PATH = "/logout"


def chapter_records(session):
    return {c.id: session.save.view(c.id)["record"] for c in session.content.chapters}


def continue_target(app):
    """Chapter for 'Chơi tiếp': the last played one if unlocked, else the first unlocked chapter that is not
    completed, else the last unlocked chapter."""
    session = app.session
    records = chapter_records(session)
    unlocked = unlocks.unlocked_chapters(session.content.chapters, records)
    if app.last_chapter in unlocked:
        run = session.save.run(app.last_chapter)
        if run is not None and not run.get("submitted"):
            return app.last_chapter
    for cid in unlocked:
        rec = records.get(cid)
        if not (rec and rec.get("completed")):
            return cid
    return unlocked[-1]


class MenuScene(Scene):
    def __init__(self, app):
        super().__init__(app)
        self.focus = FocusGroup()

    def on_enter(self):
        self._build()

    def on_resume(self):
        self._build()
        if self.app.session is not None:
            self.app.session.save.menu_return()  # menu-return sync trigger (Account mode only)

    def _sound_label(self):
        return "Âm thanh: Bật" if self.app.settings["sfx_on"] else "Âm thanh: Tắt"

    def _build(self):
        items = [
            ("Chơi tiếp", self._continue),
            ("Chọn chương", self._chapters),
            ("Ôn tập", self._review),
            ("Thống kê", self._stats),
            ("Bảng xếp hạng", self._leaderboard),
            (self._sound_label(), self._toggle_sound),
            ("Nguồn tham khảo", self._sources),
            ("Cài đặt và giới thiệu", self._settings),
        ]
        session = self.app.session
        if self.app.is_web and session is not None:
            if session.mode == MODE_ACCOUNT:
                items.append(("Đăng xuất", self._logout))
            else:
                items.append(("Đăng nhập", self._login))
                items.append(("Đăng ký", self._register))
        y = 190
        h, gap = 42, 6  # 10 buttons (web guest mode) end at y = 664, above the key hint
        buttons = []
        for i, (label, cb) in enumerate(items):
            buttons.append(Button((440, y, 400, h), label, cb, primary=(i == 0)))
            y += h + gap
        self.focus.set_buttons(buttons)

    # ------------------------------------------------------------------ actions

    def _click(self):
        self.app.play("click")

    def _continue(self):
        self._click()
        self.app.open_chapter(continue_target(self.app), brief=True)

    def _chapters(self):
        from scenes.chapter_select import ChapterSelectScene

        self._click()
        self.app.scenes.push(ChapterSelectScene(self.app))

    def _review(self):
        from scenes.review import ReviewScene

        self._click()
        self.app.scenes.push(ReviewScene(self.app, None))

    def _stats(self):
        from scenes.stats import StatsScene

        self._click()
        self.app.scenes.push(StatsScene(self.app))

    def _leaderboard(self):
        from scenes.leaderboard import LeaderboardScene

        self._click()
        self.app.scenes.push(LeaderboardScene(self.app))

    def _toggle_sound(self):
        self.app.settings["sfx_on"] = not self.app.settings["sfx_on"]
        self.app.save_settings()
        self._click()
        self.focus.focused.label = self._sound_label()

    def _sources(self):
        from scenes.sources import SourcesScene

        self._click()
        self.app.scenes.push(SourcesScene(self.app))

    def _settings(self):
        from scenes.settings import SettingsScene

        self._click()
        self.app.scenes.push(SettingsScene(self.app))

    def _login(self):
        self._click()
        self.app.navigate(LOGIN_PATH)

    def _register(self):
        self._click()
        self.app.navigate(REGISTER_PATH)

    def _logout(self):
        self._click()
        self.app.session.clear_last_owner()  # M8 removal (1): before navigating to /logout
        self.app.navigate(LOGOUT_PATH)

    # ------------------------------------------------------------------ frame

    def handle_event(self, ev):
        self.focus.handle(ev)

    def status_line(self):
        session = self.app.session
        if session is None:
            return ""
        if session.mode == MODE_ACCOUNT:
            return "Đã đăng nhập: " + (session.user or {}).get("display_name", "")
        if session.save.is_account_owner and session.save.display_name:
            return "Đã đăng nhập: " + session.save.display_name
        return "Chế độ khách"

    def draw(self, surf):
        draw_background(surf)
        text.draw(surf, config.TITLE, (640, 64), theme.FONT_HUGE, theme.ACCENT, "bold", anchor="center")
        text.draw(surf, config.SUBTITLE, (640, 116), theme.FONT_BODY, theme.TEXT_MUTED, anchor="center")
        
        # Decorative divider under title
        pygame.draw.line(surf, (75, 102, 135), (460, 140), (615, 140), 1)
        draw_icon(surf, "star", (640, 140), 12, theme.ACCENT)
        pygame.draw.line(surf, (75, 102, 135), (665, 140), (820, 140), 1)

        session = self.app.session
        if session is not None:
            text.draw(surf, self.status_line(), (640, 162), theme.FONT_SMALL, (180, 200, 225), anchor="center")
            rect = draw_badge(surf, session.badge, (surf.get_width() - 24, 24))
            if session.save.show_unsynced:
                draw_icon(surf, "unsynced", (rect.right - 112, rect.bottom + 24), 20, theme.DANGER_TEXT)
                text.draw(surf, "Chưa đồng bộ", (rect.right, rect.bottom + 24), theme.FONT_SMALL, theme.DANGER_TEXT,
                          anchor="midright")

        # Subtle backdrop panel for menu buttons
        if self.focus.buttons:
            min_y = min(b.rect.y for b in self.focus.buttons)
            max_y = max(b.rect.bottom for b in self.focus.buttons)
            panel_rect = pygame.Rect(420, min_y - 12, 440, max_y - min_y + 24)
            pygame.draw.rect(surf, theme.SHADOW, panel_rect.move(0, 4), border_radius=12)
            pygame.draw.rect(surf, (22, 34, 48, 210), panel_rect, border_radius=12)
            pygame.draw.rect(surf, (55, 78, 106), panel_rect, 1, border_radius=12)

        self.focus.draw(surf)
        text.draw(surf, "Tab / mũi tên lên-xuống để chọn, Enter để mở", (640, 700), theme.FONT_SMALL,
                  theme.TEXT_MUTED, anchor="center")
