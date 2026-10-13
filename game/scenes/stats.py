"""Stats (FR-2.10, §B11.7): per-chapter stars, best score, fragments, accuracy (first-try-correct / answered)
and play time, plus totals. Reads `record` only (N10-filtered views)."""

import pygame

from core import input as inp
from core.scene import Scene
from scenes import draw_background, draw_header
from scenes.menu import chapter_records
from ui import text, theme
from ui.widgets import Button, draw_panel

COLUMNS = (("Chương", 60), ("Sao", 470), ("Điểm cao nhất", 580), ("Mảnh ghép", 760), ("Chính xác", 900),
           ("Thời gian", 1050))


def fmt_time(seconds):
    seconds = int(seconds or 0)
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return "%d:%02d:%02d" % (h, m, s) if h else "%d:%02d" % (m, s)


def accuracy(answers):
    answered = len(answers)
    first = sum(1 for a in answers.values() if a.get("correct") and int(a.get("attempts") or 0) == 1)
    return first, answered


class StatsScene(Scene):
    def __init__(self, app):
        super().__init__(app)
        self.btn_back = Button((40, 640, 240, 56), "Quay lại (Esc)", self.close, primary=True)

    def close(self):
        self.app.play("click")
        self.app.scenes.pop()

    def handle_event(self, ev):
        if ev.kind == inp.KEY_DOWN and (ev.is_("back") or ev.is_("confirm")):
            self.close()
            return
        self.btn_back.handle(ev)

    def rows(self):
        session = self.app.session
        records = chapter_records(session)
        out = []
        for ch in session.content.chapters:
            rec = records.get(ch.id) or {}
            first, answered = accuracy(rec.get("answers") or {})
            out.append({
                "title": "%d. %s" % (ch.order, ch.title),
                "stars": int(rec.get("stars") or 0),
                "best": int(rec.get("best_score") or 0),
                "max": ch.max_score,
                "fragments": len(rec.get("fragments") or []),
                "fragments_total": len(ch.locations),
                "first": first,
                "answered": answered,
                "time": int(rec.get("play_time_s") or 0),
                "completed": bool(rec.get("completed")),
            })
        return out

    def draw(self, surf):
        draw_background(surf)
        draw_header(surf, "Thống kê", "Thành tích theo từng chương", self.app)
        panel = draw_panel(surf, (40, 120, 1200, 500))
        y = panel.y + 20
        for label, x in COLUMNS:
            text.draw(surf, label, (x, y), theme.FONT_SMALL, theme.ACCENT, "bold")
        y += 40
        rows = self.rows()
        for r in rows:
            pygame.draw.line(surf, theme.BORDER, (60, y - 8), (1220, y - 8), 1)
            text.draw_wrapped(surf, r["title"], pygame.Rect(60, y, 390, 60), theme.FONT_SMALL, theme.TEXT, "bold")
            text.draw(surf, "%d/3" % r["stars"], (470, y), theme.FONT_BODY, theme.TEXT)
            text.draw(surf, "%d/%d" % (r["best"], r["max"]), (580, y), theme.FONT_BODY, theme.TEXT)
            text.draw(surf, "%d/%d" % (r["fragments"], r["fragments_total"]), (760, y), theme.FONT_BODY, theme.TEXT)
            acc = "%d%%" % round(100.0 * r["first"] / r["answered"]) if r["answered"] else "—"
            text.draw(surf, acc, (900, y), theme.FONT_BODY, theme.TEXT)
            text.draw(surf, fmt_time(r["time"]), (1050, y), theme.FONT_BODY, theme.TEXT)
            y += 80
        pygame.draw.line(surf, theme.ACCENT, (60, y - 8), (1220, y - 8), 2)
        first = sum(r["first"] for r in rows)
        answered = sum(r["answered"] for r in rows)
        text.draw(surf, "Tổng cộng", (60, y), theme.FONT_BODY, theme.ACCENT, "bold")
        text.draw(surf, "%d/%d" % (sum(r["stars"] for r in rows), 3 * len(rows)), (470, y), theme.FONT_BODY, theme.TEXT)
        text.draw(surf, "%d" % sum(r["best"] for r in rows), (580, y), theme.FONT_BODY, theme.TEXT)
        text.draw(surf, "%d/%d" % (sum(r["fragments"] for r in rows), sum(r["fragments_total"] for r in rows)),
                  (760, y), theme.FONT_BODY, theme.TEXT)
        text.draw(surf, "%d%%" % round(100.0 * first / answered) if answered else "—", (900, y), theme.FONT_BODY,
                  theme.TEXT)
        text.draw(surf, fmt_time(sum(r["time"] for r in rows)), (1050, y), theme.FONT_BODY, theme.TEXT)
        queue = len(self.app.session.save.review_view()["items"])
        text.draw(surf, "Câu hỏi đang chờ ôn tập: %d" % queue, (60, panel.bottom - 40), theme.FONT_SMALL,
                  theme.TEXT_MUTED)
        self.btn_back.draw(surf, focused=True)
