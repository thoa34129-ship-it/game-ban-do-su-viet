"""Ôn tập (FR-2.9, §B11.3): Leitner review through logic.review.open_session.

Opening persists the new session number (SaveManager.set_review -> review_seq, dirty for account owners). Each
answer goes through answer_review and set_review; the explanation and the related event card are shown (key N
lists the card's sources, scenes/sources.py). The
session end (all items, or Esc) calls SaveManager.end_review(), the review sync trigger. Review gives no score."""

import pygame

from core import input as inp
from core.scene import Scene
from logic import review as review_logic
from scenes import draw_background, draw_header
from scenes.quest import QuestionPanel, draw_event_card
from ui import text, theme
from ui.widgets import Button, draw_panel

EMPTY_TEXT = "Không có câu hỏi cần ôn. Giỏi lắm!"


class ReviewScene(Scene):
    def __init__(self, app, chapter_id=None):
        super().__init__(app)
        self.cid = chapter_id
        self.content = app.session.content
        self.session_no = None
        self.due = []
        self.i = 0
        self.panel = None
        self.correct_count = 0
        self.finished = False
        self.ended = False
        self.btn_back = Button((490, 600, 300, 60), "Quay lại (Esc)", self.close, primary=True)

    def _filter(self):
        if self.cid is not None:
            chapter = self.content.chapter(self.cid)
            ids = chapter.question_ids if chapter else set()
            return lambda qid: qid in ids
        return lambda qid: qid in self.content.question_by_id

    def on_enter(self):
        save = self.app.session.save
        s_new, due = review_logic.open_session(save.review, self._filter())
        self.due = [it for it in due if it["question_id"] in self.content.question_by_id]
        if not self.due:
            self.finished = True
            return
        self.session_no = s_new
        save.set_review(review_logic.with_session(save.review, s_new))
        self._new_panel()

    def _new_panel(self):
        q = self.content.question_by_id[self.due[self.i]["question_id"]]
        self.panel = QuestionPanel(self.app, q, "%s:%d" % (q.id, self.session_no), 1, (100, 110, 700, 590),
                                   on_next=self.next, on_answer=self._on_answer)

    def _on_answer(self, panel, correct):
        save = self.app.session.save
        save.set_review(review_logic.answer_review(save.review, panel.q.id, bool(correct), self.session_no))
        if correct:
            self.correct_count += 1

    def next(self):
        self.i += 1
        if self.i >= len(self.due):
            self.panel = None
            self.finished = True
            self._end()
        else:
            self._new_panel()

    def _end(self):
        if self.ended or self.session_no is None:
            return
        self.ended = True
        self.app.track("review_session", self.cid, {"answered": self.i, "correct": self.correct_count})
        self.app.session.save.end_review()

    def close(self):
        self.app.play("click")
        self._end()
        self.app.scenes.pop()

    def shown_event(self):
        """The related event card shown after answering, or None."""
        if self.panel is None or not self.panel.done or not self.panel.q.event_id:
            return None
        ch = self.content.chapter(self.panel.q.chapter_id)
        return ch.event_by_id.get(self.panel.q.event_id) if ch else None

    def open_sources(self):
        ev = self.shown_event()
        if ev is None or not ev.sources:
            return
        from scenes.sources import SourcesScene

        self.app.play("click")
        self.app.scenes.push(SourcesScene(self.app, ev.title, list(ev.sources), []))

    def handle_event(self, ev):
        if ev.kind == inp.KEY_DOWN and ev.is_("back"):
            self.close()
            return
        if ev.kind == inp.KEY_DOWN and ev.is_("sources"):
            self.open_sources()
            return
        if self.panel is not None:
            self.panel.handle(ev)
            return
        if self.btn_back.handle(ev):
            return
        if ev.kind == inp.KEY_DOWN and ev.is_("confirm"):
            self.close()

    def update(self, dt):
        if self.panel is not None:
            self.panel.update(dt)

    def draw(self, surf):
        draw_background(surf)
        chapter = self.content.chapter(self.cid) if self.cid else None
        draw_header(surf, "Ôn tập", chapter.title if chapter else "Tất cả các chương", self.app)
        if self.panel is not None:
            text.draw(surf, "Câu %d/%d" % (self.i + 1, len(self.due)), (800, 86), theme.FONT_SMALL, theme.TEXT_MUTED,
                      anchor="topright")
            self.panel.draw(surf)
            side = pygame.Rect(820, 110, 400, 590)
            if self.panel.done and self.panel.q.event_id:
                ev = self.shown_event()
                if ev is not None:
                    text.draw(surf, "Sự kiện liên quan", (side.x, side.y), theme.FONT_BODY, theme.ACCENT, "bold")
                    draw_event_card(surf, self.content, ev, pygame.Rect(side.x, side.y + 36, side.w, side.h - 36))
            else:
                draw_panel(surf, side)
                text.draw_wrapped(surf, "Trả lời đúng ở 3 lần ôn liên tiếp để loại câu hỏi khỏi danh sách ôn tập.",
                                  pygame.Rect(side.x + 20, side.y + 20, side.w - 40, 200), theme.FONT_BODY,
                                  theme.TEXT_MUTED)
            return
        panel = draw_panel(surf, (290, 200, 700, 300))
        if self.session_no is None:
            msg = EMPTY_TEXT
        else:
            msg = "Đã ôn %d câu, đúng %d câu." % (len(self.due), self.correct_count)
        text.draw_wrapped(surf, msg, pygame.Rect(panel.x + 40, panel.y + 80, panel.w - 80, 160), theme.FONT_HEADING,
                          theme.TEXT, "bold", align="center")
        self.btn_back.draw(surf, focused=True)
