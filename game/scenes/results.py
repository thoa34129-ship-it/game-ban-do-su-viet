"""Results (FR-2.8, §B11.7): score breakdown, animated stars, "Kỷ lục mới!" and the buttons Ôn tập / Bản đồ /
Chương tiếp theo. The next chapter's availability reads `record` (it unlocks once this chapter is completed)."""

import pygame

from core import input as inp
from core.scene import Scene
from logic import scoring, unlocks
from logic import timeline as tl
from scenes import draw_background, draw_header
from scenes.menu import chapter_records
from ui import text, theme
from ui.widgets import Button, FocusGroup, draw_icon, draw_panel

STAR_STEP_S = 0.4


class ResultsScene(Scene):
    def __init__(self, app, chapter_id, result, prev_best=None):
        super().__init__(app)
        self.cid = chapter_id
        self.content = app.session.content
        self.chapter = self.content.chapter(chapter_id)
        self.result = result or {"score": 0, "breakdown": {"questions": 0, "timeline": 0, "speed": 0}}
        self.prev_best = prev_best
        self.t = 0.0
        self.stars = scoring.stars(self.result["score"], self.chapter.max_score)
        self.new_best = prev_best is None or self.result["score"] > prev_best
        self.next_id = self._next_chapter()
        self.btn_review = Button((150, 600, 300, 60), "Ôn tập", self.review)
        self.btn_map = Button((490, 600, 300, 60), "Bản đồ", self.to_map)
        self.btn_next = Button((830, 600, 300, 60), "Chương tiếp theo", self.next_chapter,
                               enabled=self.next_id is not None, primary=self.next_id is not None)
        self.focus = FocusGroup([self.btn_review, self.btn_map, self.btn_next],
                                next_keys=("tab", "right"), prev_keys=("tab_prev", "left"))
        if self.next_id is not None:
            self.focus.index = 2

    def _next_chapter(self):
        chapters = self.content.chapters
        ids = [c.id for c in chapters]
        i = ids.index(self.cid) if self.cid in ids else -1
        if i < 0 or i + 1 >= len(ids):
            return None
        unlocked = unlocks.unlocked_chapters(chapters, chapter_records(self.app.session))
        return ids[i + 1] if ids[i + 1] in unlocked else None

    def on_resume(self):
        self.next_id = self._next_chapter()
        self.btn_next.enabled = self.next_id is not None

    def review(self):
        from scenes.review import ReviewScene

        self.app.play("click")
        self.app.scenes.push(ReviewScene(self.app, self.cid))

    def to_map(self):
        self.app.play("click")
        self.app.scenes.pop()  # back to the world map, which shows the completed-chapter modal

    def next_chapter(self):
        if self.next_id is None:
            return
        self.app.play("click")
        self.app.open_chapter(self.next_id, brief=True)

    def handle_event(self, ev):
        if ev.kind == inp.KEY_DOWN and ev.is_("back"):
            self.to_map()
            return
        self.focus.handle(ev)

    def update(self, dt):
        self.t += dt

    def draw(self, surf):
        draw_background(surf)
        draw_header(surf, "Kết quả", self.chapter.title, self.app)
        panel = draw_panel(surf, (240, 120, 800, 450))
        bd = self.result["breakdown"]
        q = self.chapter.scored_questions
        rows = [
            ("Câu hỏi", bd.get("questions", 0), scoring.QUESTION_POINTS * q),
            ("Dòng thời gian", bd.get("timeline", 0), tl.TIMELINE_MAX),
            ("Tốc độ", bd.get("speed", 0), scoring.SPEED_MAX),
        ]
        y = panel.y + 30
        for label, value, top in rows:
            text.draw(surf, label, (panel.x + 40, y), theme.FONT_BODY, theme.TEXT)
            text.draw(surf, "%d/%d" % (value, top), (panel.right - 40, y), theme.FONT_BODY, theme.TEXT, "bold",
                      anchor="topright")
            y += 44
        pygame.draw.line(surf, theme.BORDER, (panel.x + 40, y), (panel.right - 40, y), 2)
        y += 12
        text.draw(surf, "Tổng điểm", (panel.x + 40, y), theme.FONT_HEADING, theme.ACCENT, "bold")
        text.draw(surf, "%d/%d" % (self.result["score"], self.chapter.max_score), (panel.right - 40, y),
                  theme.FONT_HEADING, theme.ACCENT, "bold", anchor="topright")
        y += 70
        shown = min(self.stars, int(self.t / STAR_STEP_S))
        for i in range(3):
            filled = i < shown
            grow = 1.0
            if filled and i == shown - 1:
                grow = min(1.0, 0.5 + (self.t - i * STAR_STEP_S) * 2)
            draw_icon(surf, "star" if filled else "star_empty", (panel.centerx - 90 + i * 90, y + 30), int(64 * grow),
                      theme.ACCENT)
        text.draw(surf, "%d/3 sao" % self.stars, (panel.centerx, y + 80), theme.FONT_BODY, theme.TEXT, anchor="center")
        if self.new_best:
            text.draw(surf, "Kỷ lục mới!", (panel.centerx, y + 116), theme.FONT_HEADING, theme.SUCCESS_TEXT, "bold",
                      anchor="center")
        elif self.prev_best is not None:
            text.draw(surf, "Điểm cao nhất: %d" % self.prev_best, (panel.centerx, y + 116), theme.FONT_BODY,
                      theme.TEXT_MUTED, anchor="center")
        if self.next_id is None:
            note = "Đây là chương cuối" if self.cid == self.content.chapters[-1].id else "Chương tiếp theo đang khóa"
            text.draw(surf, note, (self.btn_next.rect.centerx, 676), theme.FONT_SMALL, theme.TEXT_MUTED, anchor="center")
        self.focus.draw(surf)
