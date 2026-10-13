"""Cách chơi: a short how-to-play overlay.

Shown once, automatically, the first time a chapter map opens (settings flag "tutorial_seen", storage key
"settings"); reopened any time from Cài đặt → "Cách chơi". Keyboard: Enter / Esc / Space closes, Tab moves the
focus; pointer: the "Bắt đầu" button. Text >= 18 px on theme.PANEL (TEXT_PAIRS contrast)."""

import pygame

from core import input as inp
from core.scene import Scene
from ui import text, theme
from ui.widgets import Button, FocusGroup, draw_icon, draw_panel

TITLE = "Cách chơi"
STEPS = (
    ("move", "Di chuyển bằng WASD hoặc phím mũi tên, hoặc nhấp chuột / chạm vào bản đồ."),
    ("node", "Đến gần một địa điểm (vòng tròn vàng) rồi nhấn E để điều tra."),
    ("doc", "Nghe nhân vật kể và đọc kỹ tư liệu. Phím N mở danh sách nguồn của tư liệu."),
    ("alert", "Trả lời đúng TẤT CẢ câu hỏi của địa điểm để nhận mảnh ghép (mỗi câu 2 lần thử, H: gợi ý). "
              "Sai câu nào thì \"Chưa đủ chứng cứ\": địa điểm có dấu ! màu cam, hãy đọc lại tư liệu rồi điều tra lại."),
    ("fragment", "Gom đủ mảnh ghép, nhấn T mở Dòng thời gian và xếp các sự kiện, xem kết quả, rồi "
                 "vào Ôn tập ở menu để ôn các câu từng trả lời sai."),
)
FOOTER = "Mở lại bất cứ lúc nào: Cài đặt, mục \"Cách chơi\""  # no arrow glyph in the UI font
PANEL_RECT = pygame.Rect(150, 50, 980, 620)
TEXT_X = PANEL_RECT.x + 100
TEXT_W = PANEL_RECT.right - 40 - TEXT_X


def mark_seen(app):
    if not app.settings.get("tutorial_seen"):
        app.settings["tutorial_seen"] = True
        app.save_settings()


class TutorialScene(Scene):
    overlay = True

    def __init__(self, app):
        super().__init__(app)
        self.btn_close = Button((PANEL_RECT.centerx - 150, PANEL_RECT.bottom - 76, 300, 54), "Bắt đầu (Enter)",
                                self.close, primary=True)
        self.focus = FocusGroup([self.btn_close])

    def close(self):
        mark_seen(self.app)
        self.app.play("click")
        self.app.scenes.pop()

    def handle_event(self, ev):
        if ev.kind == inp.KEY_DOWN and (ev.is_("back") or ev.is_("confirm")):
            self.close()
            return
        self.focus.handle(ev)

    # ------------------------------------------------------------------ draw

    def _draw_step_icon(self, surf, kind, center):
        cx, cy = center
        if kind == "node":
            pygame.draw.circle(surf, theme.ACCENT, center, 22, 3)
            pygame.draw.circle(surf, theme.ACCENT, center, 15)
            pygame.draw.circle(surf, theme.TEXT_DARK, center, 15, 2)
            pygame.draw.circle(surf, theme.TEXT_DARK, center, 4)
        elif kind == "alert":
            pygame.draw.circle(surf, theme.ATTEMPT, center, 18)
            pygame.draw.circle(surf, theme.TEXT_DARK, center, 18, 2)
            draw_icon(surf, "alert", center, 22, theme.TEXT_DARK, 4)
        elif kind == "fragment":
            draw_icon(surf, "fragment", center, 34, theme.ACCENT)
        elif kind == "doc":
            page = pygame.Rect(0, 0, 26, 32)
            page.center = center
            pygame.draw.rect(surf, theme.TEXT, page, border_radius=3)
            for i in range(3):
                pygame.draw.line(surf, theme.PANEL, (page.x + 5, page.y + 8 + i * 7), (page.right - 5, page.y + 8 + i * 7), 2)
        else:  # move: four arrows
            for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
                tip = (cx + dx * 18, cy + dy * 18)
                base = (cx + dx * 8, cy + dy * 8)
                side = (dy * 6, dx * 6)
                pygame.draw.polygon(surf, theme.TEXT, [tip, (base[0] + side[0], base[1] + side[1]),
                                                       (base[0] - side[0], base[1] - side[1])])

    def draw(self, surf):
        shade = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
        shade.fill(theme.OVERLAY)
        surf.blit(shade, (0, 0))
        panel = draw_panel(surf, PANEL_RECT)
        text.draw(surf, TITLE, (panel.centerx, panel.y + 18), theme.FONT_TITLE, theme.ACCENT, "bold", anchor="midtop")
        y = panel.y + 78
        for i, (kind, line) in enumerate(STEPS):
            h = text.wrapped_height(line, theme.FONT_BODY, TEXT_W)
            num = text.render(str(i + 1), theme.FONT_BODY, theme.ACCENT, "bold")
            surf.blit(num, (panel.x + 24, y))
            self._draw_step_icon(surf, kind, (panel.x + 66, y + max(h, 40) // 2 - 2))
            color = theme.ATTEMPT_TEXT if kind == "alert" else theme.TEXT
            text.draw_wrapped(surf, line, pygame.Rect(TEXT_X, y, TEXT_W, h + 4), theme.FONT_BODY, color)
            y += max(h, 44) + 16
        text.draw(surf, FOOTER, (panel.centerx, self.btn_close.rect.y - 34), theme.FONT_SMALL, theme.TEXT_MUTED,
                  anchor="midtop")
        self.focus.draw(surf)
