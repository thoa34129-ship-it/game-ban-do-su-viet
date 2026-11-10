"""Hồ sơ điều tra (investigation dossier) and the first-visit mission briefing ("Nhận nhiệm vụ").

DossierScene: an overlay over the world map, opened with the HUD button "Hồ sơ (J)" or the key J and closed with
Esc, J or "Đóng (Esc)". Four tabs (keys 1-4, left/right arrows, or a click / tap on the tab):
- Nhiệm vụ: chapter title, subtitle, period, chapter.intro and a progress line;
- Địa điểm: every location with its state as icon + text (Đang khóa / Có thể điều tra / Chưa đủ chứng cứ (!) /
  Đã điều tra); a locked location names the locations to investigate first;
- Mảnh ghép: the fragments collected so far;
- Sự kiện: the events revealed by the visited locations (title, date, a two-line summary, the "Đang kiểm chứng"
  tag) with a "Nguồn (n)" button that opens the sources overlay of the event (scenes/sources.py).
Long tabs scroll with the mouse wheel, a mouse / touch drag inside the list, up/down and PgUp/PgDn. A drag that
starts on a "Nguồn" button scrolls the list and never opens it. Tab / Shift+Tab move the keyboard focus over the
"Nguồn" buttons and "Đóng"; Enter activates. Reading the dossier is not timed.

BriefingScene: pushed by the world map the first time a chapter is opened from the UI (SaveManager.needs_briefing):
the "Nhiệm vụ" text (chapter.intro, scrollable) and the button "Nhận nhiệm vụ (Enter)". Accepting (button, Enter,
Space or Esc) stores the chapter in the save (briefed_chapters) and then shows "Cách chơi" if it was never seen.

Every text is >= 18 px and every colour pair is in theme.TEXT_PAIRS (contrast >= 4.5:1).
"""

import pygame

from core import input as inp
from core.images import event_visual
from core.scene import Scene
from logic import unlocks
from scenes.quest import UNVERIFIED_TAG
from ui import text, theme
from ui.widgets import Button, FocusGroup, draw_icon, draw_panel
from world.nodes import ATTEMPTED_LABEL

TITLE = "Hồ sơ điều tra"
TABS = (("mission", "Nhiệm vụ"), ("locations", "Địa điểm"), ("fragments", "Mảnh ghép"), ("events", "Sự kiện"))
TAB_NAMES = tuple(name for name, _label in TABS)
PANEL = pygame.Rect(80, 40, 1120, 640)
TAB_W, TAB_H, TAB_GAP = 250, 44, 12
AREA = pygame.Rect(104, 164, 1056, 432)          # scrollable list (clip rect)
CLOSE = (PANEL.right - 264, PANEL.bottom - 66, 240, 50)
DRAG_SLOP = 8                                    # px of pointer travel that turn a press into a scroll drag
LINE_STEP, PAGE_STEP, WHEEL_STEP = 40, 300, 40
HINT = "1–4: chọn mục · Cuộn: lăn chuột, kéo, mũi tên, PgUp/PgDn · Esc/J: đóng"
SOURCES_BTN = (180, 12, 168, 44)                 # "Nguồn (n)": (offset from AREA.right, offset from card top, w, h)
CARD_TEXT_W = AREA.w - 220                       # event card text width (room for the "Nguồn" button)
CARD_PAD = 14
ROW_GAP = 14
BLOCK_GAP = 4
ICON_X = 18                                      # row icon centre, from AREA.x
TEXT_DX = 44                                     # row text, from AREA.x

STATUS = {
    unlocks.LOCKED: ("lock", theme.TEXT_MUTED, "Đang khóa"),
    unlocks.AVAILABLE: ("ring", theme.ACCENT, "Có thể điều tra"),
    unlocks.ATTEMPTED: ("alert", theme.ATTEMPT_TEXT, ATTEMPTED_LABEL + " (!)"),
    unlocks.COMPLETED: ("check", theme.SUCCESS_TEXT, "Đã điều tra"),
}

NO_FRAGMENTS = ("Chưa nhận mảnh ghép nào. Trả lời đúng mọi câu hỏi của một địa điểm để nhận mảnh ghép "
                "đầu tiên.")
NO_EVENTS = "Chưa phát hiện sự kiện nào. Hãy điều tra các địa điểm trên bản đồ."

BRIEF_TITLE = "Nhiệm vụ"
ACCEPT_LABEL = "Nhận nhiệm vụ (Enter)"
BRIEF_HINT = "Xem lại bất cứ lúc nào: nút Hồ sơ (J) trên bản đồ"
BRIEF_PANEL = pygame.Rect(150, 60, 980, 600)
BRIEF_AREA = pygame.Rect(BRIEF_PANEL.x + 32, BRIEF_PANEL.y + 110, BRIEF_PANEL.w - 80, 340)


# ---------------------------------------------------------------- pure helpers (no drawing)


def location_rows(chapter, completed, attempted):
    """[(location, state, names of the locations still to investigate first)] in chapter order."""
    out = []
    for loc in chapter.locations:
        state = unlocks.location_state(loc, completed, attempted)
        missing = []
        if state == unlocks.LOCKED:
            missing = [chapter.location_by_id[r].name for r in unlocks.missing_requirements(loc, completed)
                       if r in chapter.location_by_id]
        out.append((loc, state, missing))
    return out


def collected_fragments(chapter, fragment_ids):
    """[(location, fragment)] of the collected fragments, in location order."""
    have = set(fragment_ids or ())
    return [(loc, loc.fragment) for loc in chapter.locations if loc.fragment.id in have]


def discovered_events(chapter, completed, attempted):
    """Events revealed by a completed or attempted location, in bundle order (sort_key, id)."""
    seen = set(completed or ()) | set(attempted or ())
    return [ev for ev in chapter.events if ev.revealed_by_location_id in seen]


def summary_lines(line, width, n=2, size=theme.FONT_SMALL):
    """At most `n` wrapped lines of `line`; the last one ends with "…" when the text was cut."""
    lines = list(text.wrap(line, size, width))
    if len(lines) <= n:
        return lines
    lines = lines[:n]
    lines[-1] = text.ellipsize(lines[-1].rstrip() + "…", width, size)
    return lines


def progress_line(chapter, completed, fragment_ids):
    done = len([loc for loc in chapter.locations if loc.id in set(completed or ())])
    frags = len(collected_fragments(chapter, fragment_ids))
    timeline = "đã mở" if unlocks.timeline_available(chapter, completed) else "chưa mở"
    n = len(chapter.locations)
    return "Tiến độ: %d/%d địa điểm đã điều tra · Mảnh ghép %d/%d · Dòng thời gian: %s" % (done, n, frags, n, timeline)


# ---------------------------------------------------------------- scrolling


class ScrollArea:
    """Vertical scroll state of a clipped area: keys, mouse wheel and mouse / touch drag inside the area."""

    def __init__(self, rect):
        self.rect = pygame.Rect(rect)
        self.scroll = 0.0
        self.content_h = 0
        self.moved = 0
        self._drag_y = None

    @property
    def dragging(self):
        return self._drag_y is not None

    def max_scroll(self):
        return max(0, int(self.content_h) - self.rect.h)

    def clamp(self):
        self.scroll = max(0.0, min(float(self.scroll), float(self.max_scroll())))

    def scroll_by(self, dy):
        self.scroll += dy
        self.clamp()

    def key(self, ev):
        for action, dy in (("up", -LINE_STEP), ("down", LINE_STEP), ("page_up", -PAGE_STEP),
                           ("page_down", PAGE_STEP)):
            if ev.is_(action):
                self.scroll_by(dy)
                return True
        return False

    def wheel(self, ev):
        self.scroll_by(-ev.wheel * WHEEL_STEP)

    def pointer(self, ev):
        """Drag to scroll. Returns "dragging" once the pointer travelled more than DRAG_SLOP px since the press
        inside the area (also for the release that ends such a drag), else None."""
        if ev.kind == inp.POINTER_DOWN:
            if self.rect.collidepoint(ev.pos):
                self._drag_y = ev.pos[1]
                self.moved = 0
            return None
        if self._drag_y is None:
            return None
        if ev.kind == inp.POINTER_MOVE:
            dy = ev.pos[1] - self._drag_y
            self._drag_y = ev.pos[1]
            self.moved += abs(dy)
            self.scroll_by(-dy)
        elif ev.kind == inp.POINTER_UP:
            self._drag_y = None
        return "dragging" if self.moved > DRAG_SLOP else None

    def draw_bar(self, surf):
        """6 px track and thumb right of the area (same style as scenes/sources.py), only when it scrolls."""
        full, area = self.content_h, self.rect
        if full <= area.h:
            return
        track = pygame.Rect(area.right + 12, area.y, 6, area.h)
        pygame.draw.rect(surf, theme.BG_DEEP, track, border_radius=3)
        thumb_h = max(20, int(track.h * area.h / float(full)))
        thumb_y = track.y + int((track.h - thumb_h) * self.scroll / max(1, full - area.h))
        pygame.draw.rect(surf, theme.ACCENT, pygame.Rect(track.x, thumb_y, 6, thumb_h), border_radius=3)


# ---------------------------------------------------------------- text blocks


def _blocks_height(blocks, width):
    return sum(text.wrapped_height(t, s, width, w) for t, s, _c, w in blocks) + BLOCK_GAP * max(0, len(blocks) - 1)


def _draw_blocks(surf, blocks, x, y, width):
    for t, size, color, weight in blocks:
        h = text.wrapped_height(t, size, width, weight)
        text.draw_wrapped(surf, t, pygame.Rect(x, y, width, h + 2), size, color, weight)
        y += h + BLOCK_GAP


class _Row:
    """One laid-out entry of a tab: y / h relative to the top of the list, a paint(surf, top) callback and an
    optional button whose top is `btn_dy` below the row top."""

    __slots__ = ("y", "h", "paint", "button", "btn_dy", "texts")

    def __init__(self, h, paint, button=None, btn_dy=0, texts=()):
        self.y = 0
        self.h = h
        self.paint = paint
        self.button = button
        self.btn_dy = btn_dy
        self.texts = tuple(texts)   # the strings drawn by paint (layout checks and tests)


# ---------------------------------------------------------------- dossier


class DossierScene(Scene):
    overlay = True
    active_time = False   # reading is not timed (like the sources list and "Cách chơi")

    def __init__(self, app, chapter_id, completed_ids, attempted_ids, fragment_ids, tab="mission"):
        super().__init__(app)
        self.cid = chapter_id
        self.chapter = app.session.content.chapter(chapter_id)
        self.completed = list(completed_ids or ())
        self.attempted = [a for a in (attempted_ids or ()) if a not in set(self.completed)]
        self.fragment_ids = list(fragment_ids or ())
        self.scroller = ScrollArea(AREA)
        self.rows = []
        self.row_buttons = []
        self._last_focus = None
        self.btn_close = Button(CLOSE, "Đóng (Esc)", self.close, primary=True)
        n_loc = len(self.chapter.locations)
        labels = {
            "mission": "1. Nhiệm vụ",
            "locations": "2. Địa điểm",
            "fragments": "3. Mảnh ghép (%d/%d)" % (len(collected_fragments(self.chapter, self.fragment_ids)), n_loc),
            "events": "4. Sự kiện (%d/%d)" % (len(discovered_events(self.chapter, self.completed, self.attempted)),
                                              len(self.chapter.events)),
        }
        self.tab_buttons = []
        for i, name in enumerate(TAB_NAMES):
            rect = (PANEL.x + 24 + i * (TAB_W + TAB_GAP), PANEL.y + 60, TAB_W, TAB_H)
            btn = Button(rect, labels[name], self._tab_action(name), size=theme.FONT_SMALL)
            self.tab_buttons.append(btn)
        self.focus = FocusGroup([self.btn_close], next_keys=("tab",), prev_keys=("tab_prev",))
        self.tab = None
        self.select_tab(tab if tab in TAB_NAMES else "mission", sound=False)

    # ------------------------------------------------------------------ tabs and layout

    def _tab_action(self, name):
        return lambda: self.select_tab(name)

    def select_tab(self, name, sound=True):
        if name not in TAB_NAMES:
            return
        if sound and name != self.tab:
            self.app.play("click")
        self.tab = name
        for btn, tab in zip(self.tab_buttons, TAB_NAMES):
            btn.selected = tab == name
        self.scroller.scroll = 0.0
        self.rows = getattr(self, "_rows_" + name)()
        y = 0
        for row in self.rows:
            row.y = y
            y += row.h + ROW_GAP
        self.scroller.content_h = max(0, y - ROW_GAP)
        self.row_buttons = [row.button for row in self.rows if row.button is not None]
        self.focus.set_buttons(self.row_buttons + [self.btn_close], keep_index=False)
        self.focus.index = len(self.focus.buttons) - 1   # "Đóng" first; Tab goes on to the first "Nguồn"
        self._last_focus = self.focus.focused
        self._place_buttons()

    def _text_row(self, blocks, x_dx=0, icon=None, separator=False):
        width = AREA.w - x_dx - 8
        h = _blocks_height(blocks, width)

        def paint(surf, top):
            if icon is not None:
                kind, color = icon
                cy = top + text.line_height(theme.FONT_BODY, "bold") // 2 + 1
                center = (AREA.x + ICON_X, cy)
                if kind == "ring":
                    pygame.draw.circle(surf, color, center, 9, 2)
                else:
                    draw_icon(surf, kind, center, 20, color)
            _draw_blocks(surf, blocks, AREA.x + x_dx, top, width)
            if separator:
                y = top + h + ROW_GAP // 2
                pygame.draw.line(surf, theme.BORDER, (AREA.x, y), (AREA.right - 8, y), 1)

        return _Row(h, paint, texts=[b[0] for b in blocks])

    def _rows_mission(self):
        ch = self.chapter
        blocks = [(ch.title, theme.FONT_HEADING, theme.TEXT, "bold")]
        if ch.subtitle:
            blocks.append((ch.subtitle, theme.FONT_BODY, theme.TEXT_MUTED, "regular"))
        blocks += [
            ("Giai đoạn " + ch.period_label, theme.FONT_SMALL, theme.ACCENT, "bold"),
            (ch.intro, theme.FONT_BODY, theme.TEXT, "regular"),
            (progress_line(ch, self.completed, self.fragment_ids), theme.FONT_SMALL, theme.TEXT_MUTED, "regular"),
        ]
        return [self._text_row(blocks)]

    def _rows_locations(self):
        rows_data = location_rows(self.chapter, self.completed, self.attempted)
        done = sum(1 for _loc, state, _m in rows_data if state == unlocks.COMPLETED)
        head = ("%d/%d địa điểm đã điều tra. Địa điểm tiếp theo mở khi điều tra xong địa điểm trước."
                % (done, len(rows_data)))
        rows = [self._text_row([(head, theme.FONT_SMALL, theme.TEXT_MUTED, "regular")])]
        for i, (loc, state, missing) in enumerate(rows_data):
            kind, color, label = STATUS[state]
            if missing:
                label += " – cần điều tra trước: " + ", ".join(missing)
            blocks = [(loc.name, theme.FONT_BODY, theme.TEXT, "bold"),
                      (label, theme.FONT_SMALL, color, "bold"),
                      (loc.description, theme.FONT_SMALL, theme.TEXT_MUTED, "regular")]
            rows.append(self._text_row(blocks, TEXT_DX, (kind, color), separator=i < len(rows_data) - 1))
        return rows

    def _rows_fragments(self):
        got = collected_fragments(self.chapter, self.fragment_ids)
        if not got:
            return [self._text_row([(NO_FRAGMENTS, theme.FONT_BODY, theme.TEXT_MUTED, "regular")])]
        rows = []
        for loc, frag in got:
            blocks = [(frag.name, theme.FONT_BODY, theme.TEXT, "bold"),
                      ("Địa điểm: " + loc.name, theme.FONT_SMALL, theme.TEXT_MUTED, "regular"),
                      (frag.description, theme.FONT_SMALL, theme.TEXT, "regular")]
            rows.append(self._text_row(blocks, TEXT_DX, ("fragment", theme.ACCENT), separator=True))
        left = len(self.chapter.locations) - len(got)
        tail = ("Còn %d mảnh ghép chưa nhận." % left if left else
                "Đã nhận đủ %d mảnh ghép." % len(self.chapter.locations))
        rows.append(self._text_row([(tail, theme.FONT_SMALL, theme.ACCENT, "bold")]))
        return rows

    def _rows_events(self):
        events = discovered_events(self.chapter, self.completed, self.attempted)
        if not events:
            return [self._text_row([(NO_EVENTS, theme.FONT_BODY, theme.TEXT_MUTED, "regular")])]
        head = ("Đã phát hiện %d/%d sự kiện. Nút \"Nguồn\" mở danh sách tư liệu của từng sự kiện."
                % (len(events), len(self.chapter.events)))
        rows = [self._text_row([(head, theme.FONT_SMALL, theme.TEXT_MUTED, "regular")])]
        rows += [self._event_row(ev) for ev in events]
        return rows

    def _event_row(self, ev):
        title = text.ellipsize(ev.title, CARD_TEXT_W, theme.FONT_BODY, "bold")
        lines = summary_lines(ev.summary, CARD_TEXT_W)
        lh_title = text.line_height(theme.FONT_BODY, "bold")
        lh_small = text.line_height(theme.FONT_SMALL) + 2
        tag = None if ev.verified else text.render(UNVERIFIED_TAG, theme.FONT_SMALL, theme.TEXT_DARK, "bold")
        date_h = max(text.line_height(theme.FONT_SMALL, "bold"), (tag.get_height() + 6) if tag else 0)
        dx, dy, bw, bh = SOURCES_BTN
        h = CARD_PAD + lh_title + BLOCK_GAP + date_h + 6 + len(lines) * lh_small + CARD_PAD
        h = max(h, dy + bh + 12)
        btn = Button((AREA.right - dx, AREA.y, bw, bh), "Nguồn (%d)" % len(ev.sources),
                     lambda: self.open_event_sources(ev), enabled=bool(ev.sources), size=theme.FONT_SMALL)

        def paint(surf, top):
            card = pygame.Rect(AREA.x, top, AREA.w - 8, h)
            pygame.draw.rect(surf, theme.PANEL_LIGHT, card, border_radius=theme.RADIUS)
            pygame.draw.rect(surf, theme.BORDER, card, 1, border_radius=theme.RADIUS)
            pygame.draw.rect(surf, theme.ACCENT, pygame.Rect(card.x, card.y + 8, 4, card.h - 16), border_radius=2)
            x, y = card.x + 20, card.y + CARD_PAD
            text.draw(surf, title, (x, y), theme.FONT_BODY, theme.TEXT, "bold")
            y += lh_title + BLOCK_GAP
            date = text.draw(surf, ev.date_label, (x, y + (date_h - text.line_height(theme.FONT_SMALL, "bold")) // 2),
                             theme.FONT_SMALL, theme.ACCENT, "bold")
            if tag is not None:
                pill = tag.get_rect(midleft=(date.right + 20, y + date_h // 2)).inflate(16, 6)
                pygame.draw.rect(surf, theme.ACCENT, pill, border_radius=pill.h // 2)
                surf.blit(tag, tag.get_rect(center=pill.center))
            y += date_h + 6
            for line in lines:
                text.draw(surf, line, (x, y), theme.FONT_SMALL, theme.TEXT)
                y += lh_small

        texts = [title, ev.date_label] + ([UNVERIFIED_TAG] if tag is not None else []) + lines
        return _Row(h, paint, btn, dy, texts)

    def _place_buttons(self):
        top = AREA.y - int(self.scroller.scroll)
        for row in self.rows:
            if row.button is not None:
                row.button.rect.y = top + row.y + row.btn_dy

    def _visible(self, btn):
        return btn.rect.colliderect(AREA)

    def _scroll_to(self, btn):
        """Keyboard focus moved to a row button: scroll so that it lies inside the list."""
        row = next((r for r in self.rows if r.button is btn), None)
        if row is None:
            return
        top = row.y + row.btn_dy
        bottom = top + btn.rect.h
        s = self.scroller
        if top - 8 < s.scroll:
            s.scroll = top - 8
        elif bottom + 8 > s.scroll + AREA.h:
            s.scroll = bottom + 8 - AREA.h
        s.clamp()

    # ------------------------------------------------------------------ actions

    def close(self):
        self.app.play("click")
        self.app.scenes.pop()

    def open_event_sources(self, ev):
        from scenes.sources import SourcesScene

        self.app.play("click")
        vis = event_visual(ev, self.app.images)
        self.app.scenes.push(SourcesScene(self.app, ev.title, list(ev.sources), [vis[0]] if vis else []))

    # ------------------------------------------------------------------ events

    def handle_event(self, ev):
        if ev.kind == inp.KEY_DOWN:
            if ev.is_("back") or ev.is_("dossier"):
                self.close()
            elif ev.digit is not None and 1 <= ev.digit <= len(TAB_NAMES):
                self.select_tab(TAB_NAMES[ev.digit - 1])
            elif ev.is_("left") or ev.is_("right"):
                i = TAB_NAMES.index(self.tab) + (1 if ev.is_("right") else -1)
                self.select_tab(TAB_NAMES[i % len(TAB_NAMES)])
            elif self.focus.handle(ev):
                pass
            else:
                self.scroller.key(ev)
            return
        if ev.kind == inp.WHEEL:
            self.scroller.wheel(ev)
            return
        if not ev.is_pointer:
            return
        for btn in self.tab_buttons + [self.btn_close]:
            if btn.handle(ev):
                return
        if not (AREA.collidepoint(ev.pos) or self.scroller.dragging):
            return
        if self.scroller.pointer(ev) == "dragging":
            for btn in self.row_buttons:
                btn.cancel_press()
                btn.hovered = False
            self._place_buttons()
            return
        self._place_buttons()
        for btn in self.row_buttons:
            if self._visible(btn) and AREA.collidepoint(ev.pos) and btn.handle(ev):
                if ev.kind == inp.POINTER_DOWN and btn.enabled:
                    self.focus.index = self.focus.buttons.index(btn)
                    self._last_focus = btn
                return

    def update(self, dt):
        focused = self.focus.focused
        if focused is not self._last_focus:
            self._last_focus = focused
            self._scroll_to(focused)
        self.scroller.clamp()
        self._place_buttons()

    # ------------------------------------------------------------------ draw

    def draw(self, surf):
        shade = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
        shade.fill(theme.OVERLAY)
        surf.blit(shade, (0, 0))
        draw_panel(surf, PANEL)
        title = text.ellipsize("%s – %s" % (TITLE, self.chapter.title), PANEL.w - 48, theme.FONT_HEADING, "bold")
        text.draw(surf, title, (PANEL.x + 24, PANEL.y + 14), theme.FONT_HEADING, theme.ACCENT, "bold")
        for btn in self.tab_buttons:
            btn.draw(surf)
        self._place_buttons()
        old = surf.get_clip()
        surf.set_clip(AREA.clip(old))
        top = AREA.y - int(self.scroller.scroll)
        for row in self.rows:
            y = top + row.y
            if y + row.h >= AREA.y and y <= AREA.bottom:
                row.paint(surf, y)
        focused = self.focus.focused
        for btn in self.row_buttons:
            if self._visible(btn):
                btn.draw(surf, focused=btn is focused)
        surf.set_clip(old)
        self.scroller.draw_bar(surf)
        hint = text.ellipsize(HINT, self.btn_close.rect.x - 24 - (PANEL.x + 24), theme.FONT_SMALL)
        text.draw(surf, hint, (PANEL.x + 24, self.btn_close.rect.centery), theme.FONT_SMALL, theme.TEXT_MUTED,
                  anchor="midleft")
        self.btn_close.draw(surf, focused=self.btn_close is focused)


# ---------------------------------------------------------------- briefing


class BriefingScene(Scene):
    overlay = True
    active_time = False

    def __init__(self, app, chapter_id):
        super().__init__(app)
        self.cid = chapter_id
        self.chapter = app.session.content.chapter(chapter_id)
        self.scroller = ScrollArea(BRIEF_AREA)
        self.scroller.content_h = text.wrapped_height(self.chapter.intro, theme.FONT_BODY, BRIEF_AREA.w)
        self.btn_accept = Button((BRIEF_PANEL.centerx - 170, BRIEF_PANEL.bottom - 80, 340, 56), ACCEPT_LABEL,
                                 self.accept, primary=True)
        self.accepted = False

    def accept(self):
        if self.accepted:
            return
        self.accepted = True
        self.app.session.save.mark_briefed(self.cid)
        self.app.play("click")
        if not self.app.settings.get("tutorial_seen"):
            from scenes.tutorial import TutorialScene

            self.app.scenes.replace(TutorialScene(self.app))  # "Cách chơi" right after the first briefing
        else:
            self.app.scenes.pop()

    def handle_event(self, ev):
        if ev.kind == inp.KEY_DOWN:
            if ev.is_("confirm") or ev.is_("back"):
                self.accept()
            else:
                self.scroller.key(ev)
            return
        if ev.kind == inp.WHEEL:
            self.scroller.wheel(ev)
            return
        if self.btn_accept.handle(ev):
            return
        if ev.is_pointer:
            self.scroller.pointer(ev)

    def update(self, dt):
        self.scroller.clamp()

    def draw(self, surf):
        shade = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
        shade.fill(theme.OVERLAY)
        surf.blit(shade, (0, 0))
        panel = draw_panel(surf, BRIEF_PANEL)
        title = text.ellipsize("%s – %s" % (BRIEF_TITLE, self.chapter.title), panel.w - 64, theme.FONT_HEADING,
                               "bold")
        text.draw(surf, title, (panel.x + 32, panel.y + 20), theme.FONT_HEADING, theme.ACCENT, "bold")
        period = text.draw(surf, self.chapter.period_label, (panel.x + 32, panel.y + 66), theme.FONT_SMALL,
                           theme.ACCENT, "bold")
        if self.chapter.subtitle:
            sub = text.ellipsize(self.chapter.subtitle, panel.right - 32 - (period.right + 16), theme.FONT_SMALL)
            text.draw(surf, sub, (period.right + 16, panel.y + 66), theme.FONT_SMALL, theme.TEXT_MUTED)
        text.draw_wrapped(surf, self.chapter.intro, BRIEF_AREA, theme.FONT_BODY, theme.TEXT,
                          scroll=self.scroller.scroll)
        self.scroller.draw_bar(surf)
        text.draw(surf, BRIEF_HINT, (panel.centerx, self.btn_accept.rect.y - 34), theme.FONT_SMALL, theme.TEXT_MUTED,
                  anchor="midtop")
        self.btn_accept.draw(surf, focused=True)
