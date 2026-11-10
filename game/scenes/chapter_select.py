"""Chapter select (§B11.7): one card per chapter with lock state, stars, best score and period. Chapter
availability, stars and best score read `record` only (§B8 read rules)."""

import pygame

from core.scene import Scene
from logic import unlocks
from scenes import draw_background, draw_header
from scenes.menu import chapter_records
from ui import text, theme
from ui.widgets import Button, FocusGroup, draw_icon, draw_panel


CHAPTER_IMAGES = {
    "ch1_bach_dang_938": "img_ngo_quyen_dong_ho",
    "ch2_nguyen_mong_3": "img_tran_hung_dao",
    "ch3_lam_son": "img_le_loi",
}


class ChapterSelectScene(Scene):
    def __init__(self, app):
        super().__init__(app)
        self.focus = FocusGroup(next_keys=("tab", "right", "down"), prev_keys=("tab_prev", "left", "up"))
        self.cards = []

    def on_enter(self):
        self._build()

    def on_resume(self):
        self._build()

    def _build(self):
        session = self.app.session
        chapters = session.content.chapters
        self.records = chapter_records(session)
        self.unlocked = set(unlocks.unlocked_chapters(chapters, self.records))
        n = len(chapters)
        w, gap = 360, 30
        x = 640 - (n * w + (n - 1) * gap) // 2
        self.cards = []
        buttons = []
        for ch in chapters:
            rect = pygame.Rect(x, 134, w, 492)
            open_ = ch.id in self.unlocked
            label = "Chơi" if open_ else "Khóa"
            btn = Button((rect.x + 24, rect.bottom - 56, w - 48, 44), label, self._opener(ch.id), enabled=open_,
                         primary=open_)
            self.cards.append((ch, rect, btn))
            buttons.append(btn)
            x += w + gap
        back = Button((40, 642, 180, 46), "Quay lại (Esc)", self._back)
        buttons.append(back)
        self.focus.set_buttons(buttons)

    def _opener(self, cid):
        def run():
            self.app.play("click")
            self.app.open_chapter(cid, brief=True)
        return run

    def _back(self):
        self.app.play("click")
        self.app.scenes.pop()

    def handle_event(self, ev):
        if ev.kind == "key_down" and ev.is_("back"):
            self._back()
            return
        self.focus.handle(ev)

    def _chapter_thumbnail(self, cid, size):
        img_id = CHAPTER_IMAGES.get(cid)
        if img_id and self.app.images is not None:
            rec = self.app.images.records.get(img_id)
            if rec is not None:
                return self.app.images.surface(rec, size, "cover")
        return None

    def draw(self, surf):
        draw_background(surf)
        draw_header(surf, "Chọn chương", "Hoàn thành một chương để mở khóa chương tiếp theo", self.app)
        for ch, rect, _btn in self.cards:
            open_ = ch.id in self.unlocked
            rec = self.records.get(ch.id) or {}
            completed = bool(rec.get("completed"))

            # Panel background & border
            card_border = theme.ACCENT if (open_ and completed) else (theme.BORDER if open_ else (55, 72, 92))
            card_bg = theme.PANEL if open_ else (26, 36, 48)
            draw_panel(surf, rect, None, card_bg, border=card_border)

            # Top accent line for open cards
            if open_:
                pygame.draw.rect(surf, theme.ACCENT, pygame.Rect(rect.x + 12, rect.y, rect.w - 24, 3), border_radius=2)

            # Thumbnail banner
            tw, th = rect.w - 18, 120
            t_rect = pygame.Rect(rect.x + 9, rect.y + 9, tw, th)
            thumb = self._chapter_thumbnail(ch.id, (tw, th))
            if thumb is not None:
                surf.blit(thumb, t_rect)
            else:
                pygame.draw.rect(surf, theme.BG_DEEP, t_rect, border_radius=6)
                draw_icon(surf, "fragment", t_rect.center, 36, theme.ACCENT)

            pygame.draw.rect(surf, (90, 115, 140) if open_ else (50, 65, 80), t_rect, 1, border_radius=6)

            # Period badge on thumbnail (top-left)
            pw = text.text_width(ch.period_label, theme.FONT_SMALL) + 16
            p_badge = pygame.Rect(t_rect.x + 8, t_rect.y + 8, pw, 26)
            p_surf = pygame.Surface(p_badge.size, pygame.SRCALPHA)
            p_surf.fill((16, 26, 38, 220))
            surf.blit(p_surf, p_badge.topleft)
            pygame.draw.rect(surf, (180, 150, 80), p_badge, 1, border_radius=4)
            text.draw(surf, ch.period_label, (p_badge.centerx, p_badge.centery), theme.FONT_SMALL, theme.ACCENT, "bold", anchor="center")

            # Status overlay / badge
            if not open_:
                shade = pygame.Surface((tw, th), pygame.SRCALPHA)
                shade.fill((12, 18, 28, 205))
                surf.blit(shade, t_rect.topleft)
                draw_icon(surf, "lock", t_rect.center, 38, theme.TEXT_DISABLED)
            elif completed:
                # width from the rendered text (check icon 28 px + text + 10 px), kept inside the thumbnail
                cw = min(28 + text.text_width("Đã xong", theme.FONT_SMALL, "bold") + 10, t_rect.w - 16)
                c_badge = pygame.Rect(t_rect.right - 8 - cw, t_rect.y + 8, cw, 26)
                c_surf = pygame.Surface(c_badge.size, pygame.SRCALPHA)
                c_surf.fill((20, 62, 38, 225))
                surf.blit(c_surf, c_badge.topleft)
                pygame.draw.rect(surf, theme.SUCCESS_TEXT, c_badge, 1, border_radius=4)
                draw_icon(surf, "check", (c_badge.x + 14, c_badge.centery), 16, theme.SUCCESS_TEXT)
                text.draw(surf, "Đã xong", (c_badge.x + 28, c_badge.centery), theme.FONT_SMALL, theme.SUCCESS_TEXT, "bold", anchor="midleft")

            # Content info
            cy = t_rect.bottom + 10
            text.draw(surf, "CHƯƠNG %d" % ch.order, (rect.x + 20, cy), theme.FONT_SMALL, theme.ACCENT, "bold")
            cy += 22
            title_h = text.draw_wrapped(surf, ch.title, pygame.Rect(rect.x + 20, cy, rect.w - 40, 64),
                                        theme.FONT_BODY, theme.TEXT if open_ else theme.TEXT_MUTED, "bold")
            cy += title_h + 6
            sub_h = text.draw_wrapped(surf, ch.subtitle, pygame.Rect(rect.x + 20, cy, rect.w - 40, 52),
                                      theme.FONT_SMALL, theme.TEXT_MUTED)
            cy += sub_h + 8

            # Stats line (locations & events)
            meta = "%d địa danh  ·  %d sự kiện" % (len(ch.locations), len(ch.events))
            text.draw(surf, meta, (rect.x + 20, cy), theme.FONT_SMALL, (160, 182, 205) if open_ else theme.TEXT_DISABLED)

            # Stars & score anchored neatly above the play/lock button
            stars_y = rect.bottom - 110
            score_y = rect.bottom - 82
            stars = int(rec.get("stars") or 0)
            for i in range(3):
                draw_icon(surf, "star" if i < stars else "star_empty", (rect.x + 32 + i * 32, stars_y + 10), 24,
                          theme.ACCENT if open_ else theme.TEXT_DISABLED)
            text.draw(surf, "%d/3 sao" % stars, (rect.x + 132, stars_y + 10), theme.FONT_SMALL,
                      theme.TEXT if open_ else theme.TEXT_DISABLED, anchor="midleft")

            best = int(rec.get("best_score") or 0)
            if open_:
                text.draw(surf, "Điểm cao nhất: %d/%d" % (best, ch.max_score), (rect.x + 20, score_y),
                          theme.FONT_SMALL, theme.TEXT)
            else:
                text.draw(surf, "Hoàn thành chương trước để mở", (rect.x + 20, score_y), theme.FONT_SMALL,
                          theme.TEXT_DISABLED)

        self.focus.draw(surf)
