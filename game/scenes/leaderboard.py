"""Leaderboard (FR-2.10, §B11.7): top 20 from GET /api/leaderboard?limit=20 plus "Bạn: hạng X". Offline shows
"Cần kết nối mạng để xem bảng xếp hạng". The request is a PendingRequest polled every frame."""

import pygame

from core import input as inp
from core.scene import Scene
from core.session import MODE_ACCOUNT
from scenes import draw_background, draw_header
from ui import text, theme
from ui.widgets import Button, FocusGroup, draw_panel

OFFLINE_TEXT = "Cần kết nối mạng để xem bảng xếp hạng"
LIMIT = 20


class LeaderboardScene(Scene):
    def __init__(self, app):
        super().__init__(app)
        self.req = None
        self.state = "offline"
        self.items = []
        self.me = None
        self.btn_back = Button((40, 650, 240, 54), "Quay lại (Esc)", self.close, primary=True)
        self.btn_retry = Button((300, 650, 240, 54), "Thử lại", self.load)
        self.focus = FocusGroup([self.btn_back], next_keys=("tab", "right"), prev_keys=("tab_prev", "left"))

    def on_enter(self):
        self.load()

    def load(self):
        session = self.app.session
        if not session.online:
            self.state = "offline"
            return
        self.req = session.api.leaderboard(LIMIT)
        self.state = "loading"

    def close(self):
        self.app.play("click")
        self.app.scenes.pop()

    def handle_event(self, ev):
        if ev.kind == inp.KEY_DOWN and ev.is_("back"):
            self.close()
            return
        self.focus.handle(ev)

    def update(self, dt):
        if self.state != "loading" or self.req is None or not self.req.done:
            return
        res = self.req.result
        self.req = None
        if res.ok and isinstance(res.data, dict) and isinstance(res.data.get("items"), list):
            self.items = [i for i in res.data["items"] if isinstance(i, dict)][:LIMIT]
            self.me = res.data.get("me") if isinstance(res.data.get("me"), dict) else None
            self.state = "ready"
            self.focus.set_buttons([self.btn_back])
        else:
            print("[leaderboard] failed:", res.error)
            self.state = "error"
            self.focus.set_buttons([self.btn_back, self.btn_retry])

    def draw(self, surf):
        draw_background(surf)
        draw_header(surf, "Bảng xếp hạng", "Top %d người chơi theo tổng điểm cao nhất" % LIMIT, self.app)
        panel = draw_panel(surf, (40, 110, 1200, 530))
        if self.state in ("offline", "loading", "error"):
            msg = {"offline": OFFLINE_TEXT, "loading": "Đang tải bảng xếp hạng…",
                   "error": "Không tải được bảng xếp hạng. Hãy thử lại."}[self.state]
            text.draw(surf, msg, panel.center, theme.FONT_HEADING, theme.TEXT, "bold", anchor="center")
        else:
            cols = (("Hạng", 70), ("Người chơi", 170), ("Điểm", 760), ("Sao", 900), ("Chương xong", 1010))
            y = panel.y + 14
            for label, x in cols:
                text.draw(surf, label, (x, y), theme.FONT_SMALL, theme.ACCENT, "bold")
            y += 30
            if not self.items:
                text.draw(surf, "Chưa có người chơi nào trên bảng xếp hạng.", (panel.centerx, y + 60), theme.FONT_BODY,
                          theme.TEXT, anchor="center")
            mine = self.me.get("user_id") if self.me else None
            for item in self.items:
                is_me = mine is not None and item.get("user_id") == mine
                if is_me:
                    pygame.draw.rect(surf, theme.PANEL_LIGHT, pygame.Rect(56, y - 2, 1168, 23), border_radius=4)
                weight = "bold" if is_me else "regular"
                text.draw(surf, str(item.get("rank", "")), (70, y), theme.FONT_SMALL, theme.TEXT, weight)
                name = str(item.get("display_name", ""))
                lines = text.wrap(name, theme.FONT_SMALL, 560, weight)
                text.draw(surf, lines[0] if lines else "", (170, y), theme.FONT_SMALL, theme.TEXT, weight)
                text.draw(surf, str(item.get("total_score", 0)), (760, y), theme.FONT_SMALL, theme.TEXT, weight)
                text.draw(surf, str(item.get("total_stars", 0)), (900, y), theme.FONT_SMALL, theme.TEXT, weight)
                text.draw(surf, str(item.get("chapters_completed", 0)), (1010, y), theme.FONT_SMALL, theme.TEXT, weight)
                y += 23
            if self.me:
                note = "Bạn: hạng %s" % self.me.get("rank")
            elif self.app.session.mode == MODE_ACCOUNT:
                note = "Bạn chưa có hạng – hãy hoàn thành một địa điểm khi đang trực tuyến."
            else:
                note = "Đăng nhập để có tên trên bảng xếp hạng."
            text.draw(surf, note, (640, 676), theme.FONT_BODY, theme.ACCENT, "bold", anchor="midleft")
        self.focus.draw(surf)
