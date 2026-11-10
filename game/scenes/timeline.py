"""Timeline scene (FR-2.7, §B11.6).

N slots (2 rows if N > 6) and a tray shuffled with logic.timeline.initial_tray (seeded by the run_id; the tray
never starts fully correct). Mouse/touch: drag a card onto a slot, or tap a card then tap a slot. Keyboard: Tab
selects a card (and finally the "Nộp kết luận" button), left/right choose the slot, Enter places the card,
Backspace returns the slot's card to the tray. After "Nộp kết luận" every card shows a check or cross icon with its
date, the correct order is revealed step by step, and "Tiếp tục" opens Results. One submit per run."""

import math

import pygame

from core import input as inp
from core.scene import Scene
from logic import scoring
from logic import timeline as tl
from scenes import draw_background, draw_header
from ui import text, theme
from ui.widgets import Button, draw_icon, draw_panel

CHECK = "check"
REVEAL_STEP_S = 0.35
SUBMIT_LABEL = "Nộp kết luận"   # submit button (the player hands in the investigation's conclusion)


class TimelineScene(Scene):
    active_time = True

    def __init__(self, app, chapter_id):
        super().__init__(app)
        self.cid = chapter_id
        self.content = app.session.content
        self.chapter = self.content.chapter(chapter_id)
        self.sort_keys = self.chapter.sort_keys()
        self.ids = [e.id for e in self.chapter.timeline_events]
        run = app.session.save.run(chapter_id) or {}
        self.run_id = run.get("run_id", "norun")
        self.n = len(self.ids)
        self.slots = [None] * self.n
        self.tray = tl.initial_tray(self.ids, self.sort_keys, self.run_id)
        self.selected = self.tray[0] if self.tray else None
        self.cursor = 0
        self.drag = None          # (card_id, (dx, dy), pos)
        self._press = None        # (card_id, pos) for tap-vs-drag
        self.submitted = False
        self.result = None
        self.marks = None
        self.prev_best = None
        self.reveal_t = 0.0
        rows = 1 if self.n <= 6 else 2
        self.per_row = int(math.ceil(self.n / float(rows))) if self.n else 1
        gap = 14
        self.card_w = min(290, (1200 - gap * (self.per_row - 1)) // max(1, self.per_row))
        self.card_h = 120 if rows == 1 else 92
        self.gap = gap
        self.slot_rects = []
        for i in range(self.n):
            r, c = divmod(i, self.per_row)
            x = 640 - (self.per_row * self.card_w + (self.per_row - 1) * gap) // 2 + c * (self.card_w + gap)
            self.slot_rects.append(pygame.Rect(x, 140 + r * (self.card_h + 28), self.card_w, self.card_h))
        self.tray_top = 140 + rows * (self.card_h + 28) + 22
        self.btn_check = Button((900, 640, 300, 56), SUBMIT_LABEL, self.submit, enabled=False, primary=True)
        self.btn_continue = Button((900, 640, 300, 56), "Tiếp tục (Enter)", self.go_results, primary=True)
        self.btn_back = Button((60, 640, 240, 56), "Về bản đồ (Esc)", self.back)

    def counts_active_time(self):
        return not self.submitted

    # ------------------------------------------------------------------ layout

    def event(self, eid):
        return self.chapter.event_by_id[eid]

    def tray_rects(self):
        out = {}
        for i, eid in enumerate(self.tray):
            r, c = divmod(i, self.per_row)
            x = 640 - (self.per_row * self.card_w + (self.per_row - 1) * self.gap) // 2 + c * (self.card_w + self.gap)
            out[eid] = pygame.Rect(x, self.tray_top + r * (self.card_h + 12), self.card_w, self.card_h)
        return out

    def card_at(self, pos):
        for i, eid in enumerate(self.slots):
            if eid is not None and self.slot_rects[i].collidepoint(pos):
                return eid
        for eid, rect in self.tray_rects().items():
            if rect.collidepoint(pos):
                return eid
        return None

    def slot_at(self, pos):
        for i, rect in enumerate(self.slot_rects):
            if rect.inflate(10, 10).collidepoint(pos):
                return i
        return None

    # ------------------------------------------------------------------ model

    @property
    def full(self):
        return all(s is not None for s in self.slots)

    def _where(self, eid):
        if eid in self.slots:
            return ("slot", self.slots.index(eid))
        if eid in self.tray:
            return ("tray", self.tray.index(eid))
        return None

    def place(self, eid, slot):
        """Put card `eid` into `slot`; an occupying card swaps into the source slot or returns to the tray."""
        if self.submitted or not 0 <= slot < self.n or eid not in self.ids:
            return
        src = self._where(eid)
        other = self.slots[slot]
        if other == eid:
            return
        if src[0] == "slot":
            self.slots[src[1]] = other
        else:
            self.tray.remove(eid)
            if other is not None:
                self.tray.insert(src[1], other)
        self.slots[slot] = eid
        self.btn_check.enabled = self.full
        self.app.play("click")

    def to_tray(self, slot):
        if self.submitted or not 0 <= slot < self.n or self.slots[slot] is None:
            return
        self.tray.append(self.slots[slot])
        self.slots[slot] = None
        self.btn_check.enabled = False

    def _focusables(self):
        return list(self.tray) + [s for s in self.slots if s is not None] + [CHECK]

    def cycle(self, step):
        items = self._focusables()
        if self.selected in items:
            i = (items.index(self.selected) + step) % len(items)
        else:
            i = 0
        self.selected = items[i]

    def submit(self):
        if self.submitted or not self.full:
            return
        save = self.app.session.save
        order = list(self.slots)
        view = save.view(self.cid)["run"] or {}
        run = save.run(self.cid) or {}
        rec = save.record(self.cid)
        self.prev_best = int(rec["best_score"]) if rec and rec.get("best_breakdown") else None
        self.result = scoring.run_result(view.get("answers") or {}, self.chapter.scored_question_ids, order,
                                         self.sort_keys, float(run.get("active_time_s") or 0.0))
        save.submit_timeline(self.cid, order, self.result)
        self.submitted = True
        self.marks = tl.card_marks(order, self.sort_keys)
        self.selected = None
        points = self.result["breakdown"]["timeline"]
        stars = scoring.stars(self.result["score"], self.chapter.max_score)
        self.app.track("timeline_submit", self.cid, {"run_id": self.run_id, "points": points})
        self.app.track("chapter_complete", self.cid, {"run_id": self.run_id, "score": self.result["score"],
                                                      "stars": stars})
        self.app.play("correct" if points == tl.TIMELINE_MAX else "wrong")

    def go_results(self):
        from scenes.results import ResultsScene

        if not self.submitted:
            return
        self.app.play("click")
        self.app.scenes.replace(ResultsScene(self.app, self.cid, self.result, self.prev_best))

    def back(self):
        self.app.play("click")
        self.app.scenes.pop()

    # ------------------------------------------------------------------ events

    def handle_event(self, ev):
        if self.submitted:
            if self.btn_continue.handle(ev):
                return
            if ev.kind == inp.KEY_DOWN and (ev.is_("confirm") or ev.is_("back")):
                self.go_results()
            return
        for b in (self.btn_check, self.btn_back):
            if b.handle(ev):
                return
        if ev.kind == inp.KEY_DOWN:
            if ev.is_("back"):
                self.back()
            elif ev.is_("tab"):
                self.cycle(1)
            elif ev.is_("tab_prev"):
                self.cycle(-1)
            elif ev.is_("left"):
                self.cursor = (self.cursor - 1) % self.n
            elif ev.is_("right"):
                self.cursor = (self.cursor + 1) % self.n
            elif ev.is_("remove"):
                self.to_tray(self.cursor)
            elif ev.is_("confirm"):
                if self.selected == CHECK:
                    self.submit()
                elif self.selected is not None:
                    self.place(self.selected, self.cursor)
                    self.selected = self.tray[0] if self.tray else CHECK
                    empty = [i for i, s in enumerate(self.slots) if s is None]
                    if empty:
                        self.cursor = empty[0]
            return
        if ev.kind == inp.POINTER_DOWN:
            eid = self.card_at(ev.pos)
            if eid is not None:
                rect = self._rect_of(eid)
                self._press = (eid, ev.pos)
                self.drag = (eid, (ev.pos[0] - rect.x, ev.pos[1] - rect.y), ev.pos)
                return
            slot = self.slot_at(ev.pos)
            if slot is not None and self.selected not in (None, CHECK):
                self.place(self.selected, slot)
                self.selected = self.tray[0] if self.tray else CHECK
        elif ev.kind == inp.POINTER_MOVE and self.drag is not None:
            self.drag = (self.drag[0], self.drag[1], ev.pos)
        elif ev.kind == inp.POINTER_UP and self.drag is not None:
            eid = self.drag[0]
            moved = self._press is not None and math.hypot(ev.pos[0] - self._press[1][0], ev.pos[1] - self._press[1][1]) > 8
            self.drag = None
            self._press = None
            if not moved:
                self.selected = eid  # tap: select, then tap a slot
                return
            slot = self.slot_at(ev.pos)
            if slot is not None:
                self.place(eid, slot)
            elif ev.pos[1] >= self.tray_top - 20 and eid in self.slots:
                self.to_tray(self.slots.index(eid))

    def _rect_of(self, eid):
        if eid in self.slots:
            return self.slot_rects[self.slots.index(eid)]
        return self.tray_rects()[eid]

    # ------------------------------------------------------------------ frame

    def update(self, dt):
        if self.submitted:
            self.reveal_t += dt

    def _draw_card(self, surf, eid, rect, highlight=False, mark=None, show_date=False):
        pygame.draw.rect(surf, theme.SHADOW, rect.move(0, 3), border_radius=8)
        pygame.draw.rect(surf, theme.PANEL_LIGHT, rect, border_radius=8)
        pygame.draw.rect(surf, theme.FOCUS if highlight else theme.BORDER, rect, 3 if highlight else 1, border_radius=8)
        ev = self.event(eid)
        inner = pygame.Rect(rect.x + 8, rect.y + 6, rect.w - (36 if mark is not None else 16),
                            rect.h - (34 if show_date else 12))
        lh = text.line_height(theme.FONT_SMALL, "bold")
        lines = text.wrap(ev.title, theme.FONT_SMALL, inner.w, "bold")
        fit = max(1, inner.h // lh)
        if len(lines) > fit:  # never cut a line in half: show what fits and end with an ellipsis
            lines = lines[:fit]
            last = lines[-1]
            while last and text.text_width(last + "…", theme.FONT_SMALL, "bold") > inner.w:
                last = last[:-1]
            lines[-1] = last.rstrip() + "…"
        for i, line in enumerate(lines):
            text.draw(surf, line, (inner.x, inner.y + i * lh), theme.FONT_SMALL, theme.TEXT, "bold")
        if show_date:
            text.draw(surf, ev.date_label, (rect.x + 8, rect.bottom - 26), theme.FONT_SMALL, theme.ACCENT, "bold")
        if mark is not None:
            color = theme.SUCCESS_TEXT if mark else theme.DANGER_TEXT
            pygame.draw.circle(surf, theme.BG_DEEP, (rect.right - 14, rect.y + 14), 13)
            draw_icon(surf, "check" if mark else "cross", (rect.right - 14, rect.y + 14), 18, color)

    def draw(self, surf):
        draw_background(surf)
        draw_header(surf, "Dòng thời gian", self.chapter.title, self.app)
        if not self.submitted:
            text.draw(surf, "Kéo thẻ vào ô (sớm nhất ở ô 1). Bàn phím: Tab chọn thẻ, trái/phải chọn ô, "
                      "Enter đặt thẻ, Backspace trả thẻ.", (40, 604), theme.FONT_SMALL, theme.TEXT_MUTED)
        for i, rect in enumerate(self.slot_rects):
            cursor = i == self.cursor and not self.submitted
            pygame.draw.rect(surf, theme.BG_DEEP, rect, border_radius=8)
            pygame.draw.rect(surf, theme.FOCUS if cursor else theme.BORDER, rect, 3 if cursor else 1, border_radius=8)
            text.draw(surf, str(i + 1), (rect.x + 10, rect.y - 24), theme.FONT_SMALL, theme.ACCENT, "bold")
            eid = self.slots[i]
            if eid is not None and not (self.drag and self.drag[0] == eid and self._moved()):
                mark = self.marks[i] if self.marks is not None else None
                self._draw_card(surf, eid, rect, highlight=(eid == self.selected), mark=mark,
                                show_date=self.submitted)
        if not self.submitted:
            text.draw(surf, "Thẻ sự kiện", (40, self.tray_top - 32), theme.FONT_BODY, theme.ACCENT, "bold")
            for eid, rect in self.tray_rects().items():
                if self.drag and self.drag[0] == eid and self._moved():
                    continue
                self._draw_card(surf, eid, rect, highlight=(eid == self.selected))
            self.btn_back.draw(surf)
            self.btn_check.label = (SUBMIT_LABEL if self.btn_check.enabled
                                    else "%s (điền đủ %d ô)" % (SUBMIT_LABEL, self.n))
            self.btn_check.draw(surf, focused=self.selected == CHECK)
            if self.drag and self._moved():
                eid, (dx, dy), pos = self.drag
                self._draw_card(surf, eid, pygame.Rect(pos[0] - dx, pos[1] - dy, self.card_w, self.card_h), True)
        else:
            self._draw_reveal(surf)

    def _moved(self):
        if self.drag is None or self._press is None:
            return False
        pos, start = self.drag[2], self._press[1]
        return math.hypot(pos[0] - start[0], pos[1] - start[1]) > 8

    def _draw_reveal(self, surf):
        correct = tl.correct_order(self.ids, self.sort_keys)
        shown = min(len(correct), int(self.reveal_t / REVEAL_STEP_S) + 1)
        text.draw(surf, "Thứ tự đúng", (40, self.tray_top - 32), theme.FONT_BODY, theme.ACCENT, "bold")
        for i, eid in enumerate(correct[:shown]):
            r, c = divmod(i, self.per_row)
            x = 640 - (self.per_row * self.card_w + (self.per_row - 1) * self.gap) // 2 + c * (self.card_w + self.gap)
            self._draw_card(surf, eid, pygame.Rect(x, self.tray_top + r * (self.card_h + 12), self.card_w, self.card_h),
                            show_date=True)
        pts = self.result["breakdown"]["timeline"]
        ok = pts == tl.TIMELINE_MAX
        panel = draw_panel(surf, (60, 630, 600, 76))
        draw_icon(surf, "check" if ok else "cross", (panel.x + 30, panel.centery), 26,
                  theme.SUCCESS_TEXT if ok else theme.DANGER_TEXT)
        text.draw(surf, "Điểm dòng thời gian: %d/%d" % (pts, tl.TIMELINE_MAX), (panel.x + 56, panel.centery),
                  theme.FONT_BODY, theme.TEXT, "bold", anchor="midleft")
        self.btn_continue.draw(surf, focused=True)
