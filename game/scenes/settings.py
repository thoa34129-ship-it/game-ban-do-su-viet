"""Settings (§B11.7): SFX on/off and volume (saved under the storage key "settings"), the credits panel
"Giới thiệu" (fonts, sounds, map note, Wikimedia Commons image credits, content sources) and "Cách chơi"
(reopens the how-to-play overlay, scenes/tutorial.py)."""

import pygame

from core import config
from core import input as inp
from core.images import credit_lines, unclear_credit_lines
from core.scene import Scene
from scenes import MAP_NOTE, draw_background, draw_header
from ui import text, theme
from ui.widgets import Button, FocusGroup, draw_panel

VOLUME_STEP = 0.1


def credits_text(app):
    lines = [
        config.TITLE + " – trò chơi điều tra lịch sử Việt Nam.",
        "Phông chữ: Be Vietnam Pro – SIL Open Font License 1.1.",
        "Âm thanh: Kenney Interface Sounds – CC0 (kenney.nl).",
        "Bản đồ: " + MAP_NOTE,
    ]
    credit = (app.map_geo or {}).get("credit")
    if credit:
        lines.append(credit)
    lib = app.images
    if lib.records:
        free = credit_lines(lib)
        unclear = unclear_credit_lines(lib)
        if free:
            lines.append("Ảnh tư liệu (Wikimedia Commons): " + "; ".join(free) + ".")
        if unclear:
            lines.append("Ảnh chưa rõ giấy phép (chỉ dùng cho mục đích học tập phi thương mại; tác giả/chủ sở hữu "
                         "có thể liên hệ nhóm để gỡ): " + "; ".join(unclear) + ".")
        lines.append("Danh sách đầy đủ, liên kết và giấy phép: mục \"Nguồn tham khảo\" ở menu chính và trang /about.")
    lines.append("Thư viện: pygame-ce, pygbag (WebAssembly).")
    if app.session is not None:
        titles = [s.title for s in app.session.content.sources.values() if s.kind != "web"]
        if titles:
            lines.append("Nguồn tư liệu: " + "; ".join(titles) + ".")
    lines.append("Các sự kiện gắn nhãn \"Đang kiểm chứng\" chưa được đối chiếu với bản in của nguồn.")
    return "\n".join(lines)


class SettingsScene(Scene):
    def __init__(self, app):
        super().__init__(app)
        self.show_credits = False
        self.scroll = 0.0
        self.btn_sound = Button((80, 150, 420, 56), "", self.toggle_sound)
        self.btn_down = Button((80, 230, 120, 56), "Giảm", lambda: self.change_volume(-VOLUME_STEP))
        self.btn_up = Button((380, 230, 120, 56), "Tăng", lambda: self.change_volume(VOLUME_STEP))
        self.btn_credits = Button((80, 310, 420, 56), "Giới thiệu", self.toggle_credits)
        self.btn_howto = Button((80, 390, 420, 56), "Cách chơi", self.open_tutorial)
        self.btn_back = Button((80, 470, 420, 56), "Quay lại (Esc)", self.close, primary=True)
        self.focus = FocusGroup([self.btn_sound, self.btn_down, self.btn_up, self.btn_credits, self.btn_howto,
                                 self.btn_back])
        self._labels()

    def _labels(self):
        s = self.app.settings
        self.btn_sound.label = "Âm thanh: Bật" if s["sfx_on"] else "Âm thanh: Tắt"
        self.btn_credits.label = "Ẩn giới thiệu" if self.show_credits else "Giới thiệu"

    def toggle_sound(self):
        self.app.settings["sfx_on"] = not self.app.settings["sfx_on"]
        self.app.save_settings()
        self.app.play("click")
        self._labels()

    def change_volume(self, delta):
        v = round(max(0.0, min(1.0, self.app.settings["volume"] + delta)), 2)
        self.app.settings["volume"] = v
        self.app.save_settings()
        self.app.play("click")

    def toggle_credits(self):
        self.show_credits = not self.show_credits
        self.scroll = 0.0
        self._labels()

    def open_tutorial(self):
        from scenes.tutorial import TutorialScene

        self.app.play("click")
        self.app.scenes.push(TutorialScene(self.app))

    def close(self):
        self.app.play("click")
        self.app.scenes.pop()

    def handle_event(self, ev):
        if ev.kind == inp.KEY_DOWN:
            if ev.is_("back"):
                self.close()
                return
            if ev.is_("left") and self.focus.focused in (self.btn_down, self.btn_up):
                self.change_volume(-VOLUME_STEP)
                return
            if ev.is_("right") and self.focus.focused in (self.btn_down, self.btn_up):
                self.change_volume(VOLUME_STEP)
                return
            if self.show_credits and ev.is_("page_down"):
                self.scroll += 120
            elif self.show_credits and ev.is_("page_up"):
                self.scroll -= 120
        if ev.kind == inp.WHEEL and self.show_credits:
            self.scroll -= ev.wheel * 40
        self.focus.handle(ev)

    def update(self, dt):
        self.scroll = max(0.0, self.scroll)

    def draw(self, surf):
        draw_background(surf)
        draw_header(surf, "Cài đặt", "Âm thanh và giới thiệu", self.app)
        text.draw(surf, "Âm lượng: %d%%" % round(self.app.settings["volume"] * 100), (290, 258), theme.FONT_BODY,
                  theme.TEXT, "bold", anchor="center")
        self.focus.draw(surf)
        text.draw_wrapped(surf, "Mũi tên trái/phải chỉnh âm lượng khi đang chọn Giảm/Tăng.",
                          pygame.Rect(80, 550, 420, 60), theme.FONT_SMALL, theme.TEXT_MUTED)
        if self.show_credits:
            panel = draw_panel(surf, (540, 120, 700, 570), "Giới thiệu")
            area = pygame.Rect(panel.x + 20, panel.y + 56, panel.w - 40, panel.h - 76)
            full = text.draw_wrapped(surf, credits_text(self.app), area, theme.FONT_SMALL, theme.TEXT, scroll=self.scroll,
                                     spacing=4)
            self.scroll = min(self.scroll, max(0.0, full - area.h))
