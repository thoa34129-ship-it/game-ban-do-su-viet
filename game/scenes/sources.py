"""Nguồn tham khảo: scrollable list of historical sources and image credits.

- SourcesScene(app) (main menu "Nguồn tham khảo"): every source of the content bundle grouped by kind, then every
  image of the manifest (unclear-license images under their own heading) and a pointer to the web /about page.
- SourcesScene(app, title, refs, image_recs) (quest document / event cards, key N or the "Nguồn" button): an
  overlay over the calling scene with only the given source references (title, locator, author, publisher,
  year, link) and images (title, author, license, source page). The calling scene keeps its state.
Scrolling: mouse wheel, drag, arrow keys, PgUp/PgDn. Esc, N, Enter or "Đóng (Esc)" closes.
"""

import pygame

from core import input as inp
from core.images import is_unclear
from core.scene import Scene
from scenes import draw_background, draw_header
from ui import text, theme
from ui.widgets import Button, FocusGroup, draw_panel

TITLE = "Nguồn tham khảo"
SUBTITLE = "Tư liệu lịch sử và ảnh dùng trong trò chơi"
KIND_LABELS = {"primary": "Sử liệu gốc", "scholarly": "Công trình nghiên cứu", "textbook": "Sách giáo khoa",
               "web": "Trang web"}
KIND_ORDER = ("primary", "scholarly", "textbook", "web")
ABOUT_LINE = "Danh sách đầy đủ có liên kết: trang /about trên web."
MENU_LINE = "Toàn bộ nguồn: mục \"Nguồn tham khảo\" ở menu chính và trang /about trên web."
SCROLL_HINT = "Cuộn: lăn chuột, mũi tên, PgUp/PgDn"
HEADING_GAP = 14
ITEM_GAP = 8

HEADING, ITEM, DETAIL = "heading", "item", "detail"


def _heading(t):
    return (t, theme.FONT_BODY, theme.ACCENT, "bold", HEADING)


def _item(t):
    return (t, theme.FONT_SMALL, theme.TEXT, "bold", ITEM)


def _detail(t):
    return (t, theme.FONT_SMALL, theme.TEXT_MUTED, "regular", DETAIL)


def _source_details(src, full):
    out = []
    pub = ", ".join(str(v) for v in (src.publisher, src.year) if v not in (None, ""))
    who = "; ".join(str(v) for v in (src.author, pub) if v)
    if who:
        out.append(_detail(who))
    if src.url:
        out.append(_detail("Liên kết: %s" % src.url))
    if full and src.note:
        out.append(_detail("Ghi chú: %s" % src.note))
    return out


def _image_blocks(rec):
    out = [_item("%s" % rec.get("title")),
           _detail("Tác giả: %s · Giấy phép: %s" % (rec.get("author"), rec.get("license")))]
    if rec.get("site_name"):
        out.append(_detail("Trang: %s" % rec.get("site_name")))
    page = rec.get("commons_page_url") or rec.get("source_page_url")
    if page:
        out.append(_detail("Trang nguồn: %s" % page))
    if rec.get("license_url"):
        out.append(_detail("Văn bản giấy phép: %s" % rec.get("license_url")))
    return out


def sources_text(app, refs=None, image_recs=None):
    """(text, size, color, weight, role) blocks. refs=None: every source (grouped by kind) and, when image_recs is
    also None, every image of app.images; otherwise only the given SourceRefs / image records."""
    content = app.content
    sources = content.sources if content is not None else {}
    blocks = []
    if refs is None:
        groups = {}
        for src in sources.values():
            groups.setdefault(src.kind, []).append(src)
        kinds = [k for k in KIND_ORDER if k in groups] + sorted(k for k in groups if k not in KIND_ORDER)
        for kind in kinds:
            blocks.append(_heading("Tư liệu lịch sử – %s" % KIND_LABELS.get(kind, kind)))
            for src in groups[kind]:
                blocks.append(_item(src.title))
                blocks.extend(_source_details(src, True))
    elif refs:
        blocks.append(_heading("Tư liệu lịch sử"))
        for ref in refs:
            src = sources.get(ref.source_id)
            blocks.append(_item(src.title if src is not None else ref.source_id))
            blocks.append((("Vị trí: %s" % ref.locator), theme.FONT_SMALL, theme.TEXT, "regular", DETAIL))
            if src is not None:
                blocks.extend(_source_details(src, False))
    if image_recs is None and refs is None:
        recs = sorted(app.images.records.values(), key=lambda r: str(r.get("file")))
        free = [r for r in recs if not is_unclear(r)]
        unclear = [r for r in recs if is_unclear(r)]
        if free:
            blocks.append(_heading("Ảnh tư liệu (Wikimedia Commons)"))
            for rec in free:
                blocks.extend(_image_blocks(rec))
        if unclear:
            blocks.append(_heading("Ảnh chưa rõ giấy phép"))
            blocks.append(_detail("Chỉ dùng cho mục đích học tập phi thương mại; tác giả/chủ sở hữu có thể liên hệ "
                                  "nhóm để gỡ."))
            for rec in unclear:
                blocks.extend(_image_blocks(rec))
    elif image_recs:
        blocks.append(_heading("Ảnh"))
        for rec in image_recs:
            if is_unclear(rec):
                blocks.append(_detail("Ảnh chưa rõ giấy phép – chỉ dùng cho mục đích học tập phi thương mại."))
            blocks.extend(_image_blocks(rec))
    blocks.append(_detail(ABOUT_LINE if refs is None else MENU_LINE))
    return blocks


def _gap(role, first):
    if first:
        return 0
    return HEADING_GAP if role == HEADING else (ITEM_GAP if role == ITEM else 0)


class SourcesScene(Scene):
    def __init__(self, app, title=TITLE, refs=None, image_recs=None):
        super().__init__(app)
        self.title = title
        self.overlay = refs is not None   # per-document list: drawn over the calling scene like a dialog
        self.blocks = sources_text(app, refs, image_recs)
        self.scroll = 0.0
        self._drag_y = None
        if self.overlay:
            self.panel = pygame.Rect(120, 50, 1040, 620)
            self.area = pygame.Rect(self.panel.x + 24, self.panel.y + 64, self.panel.w - 64, self.panel.h - 144)
            btn = (self.panel.right - 264, self.panel.bottom - 66, 240, 50)
        else:
            self.panel = pygame.Rect(40, 110, 1200, 520)
            self.area = pygame.Rect(self.panel.x + 24, self.panel.y + 20, self.panel.w - 64, self.panel.h - 40)
            btn = (40, 646, 240, 54)
        self.btn_close = Button(btn, "Đóng (Esc)", self.close, primary=True)
        self.focus = FocusGroup([self.btn_close], next_keys=("tab",), prev_keys=("tab_prev",))

    # ------------------------------------------------------------------ layout

    def _heights(self):
        out = []
        for i, (t, size, _c, weight, role) in enumerate(self.blocks):
            out.append((_gap(role, i == 0), text.wrapped_height(t, size, self.area.w, weight)))
        return out

    def content_height(self):
        return sum(g + h for g, h in self._heights())

    def max_scroll(self):
        return max(0, self.content_height() - self.area.h)

    # ------------------------------------------------------------------ events

    def close(self):
        self.app.play("click")
        self.app.scenes.pop()

    def handle_event(self, ev):
        if ev.kind == inp.KEY_DOWN:
            if ev.is_("back") or ev.is_("sources"):
                self.close()
                return
            step = {"up": -40, "down": 40, "page_up": -300, "page_down": 300}
            for action, dy in step.items():
                if ev.is_(action):
                    self.scroll += dy
                    return
            self.focus.handle(ev)
            return
        if ev.kind == inp.WHEEL:
            self.scroll -= ev.wheel * 40
            return
        if self.focus.handle(ev):
            return
        if ev.kind == inp.POINTER_DOWN and self.area.collidepoint(ev.pos):
            self._drag_y = ev.pos[1]
        elif ev.kind == inp.POINTER_MOVE and self._drag_y is not None:
            self.scroll -= ev.pos[1] - self._drag_y
            self._drag_y = ev.pos[1]
        elif ev.kind == inp.POINTER_UP:
            self._drag_y = None

    def update(self, dt):
        self.scroll = max(0.0, min(self.scroll, float(self.max_scroll())))

    # ------------------------------------------------------------------ draw

    def draw(self, surf):
        if self.overlay:
            shade = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
            shade.fill(theme.OVERLAY)
            surf.blit(shade, (0, 0))
            draw_panel(surf, self.panel)
            from scenes.quest import ellipsize

            title = ellipsize("Nguồn – %s" % self.title, theme.FONT_HEADING, self.panel.w - 48)
            text.draw(surf, title, (self.panel.x + 24, self.panel.y + 16), theme.FONT_HEADING, theme.ACCENT, "bold")
            text.draw(surf, SCROLL_HINT, (self.panel.x + 24, self.btn_close.rect.centery), theme.FONT_SMALL,
                      theme.TEXT_MUTED, anchor="midleft")
        else:
            draw_background(surf)
            draw_header(surf, self.title, SUBTITLE, self.app)
            draw_panel(surf, self.panel)
            text.draw(surf, SCROLL_HINT + " · Esc: quay lại", (self.btn_close.rect.right + 24,
                                                               self.btn_close.rect.centery),
                      theme.FONT_SMALL, theme.TEXT_MUTED, anchor="midleft")
        area = self.area
        old = surf.get_clip()
        surf.set_clip(area.clip(old))
        y = area.y - int(self.scroll)
        for (t, size, color, weight, _role), (gap, h) in zip(self.blocks, self._heights()):
            y += gap
            if y + h >= area.y and y <= area.bottom:
                text.draw_wrapped(surf, t, pygame.Rect(area.x, y, area.w, h), size, color, weight)
            y += h
        surf.set_clip(old)
        full = self.content_height()
        if full > area.h:
            track = pygame.Rect(area.right + 12, area.y, 6, area.h)
            pygame.draw.rect(surf, theme.BG_DEEP, track, border_radius=3)
            frac = area.h / float(full)
            thumb_h = max(20, int(track.h * frac))
            thumb_y = track.y + int((track.h - thumb_h) * self.scroll / max(1, full - area.h))
            pygame.draw.rect(surf, theme.ACCENT, pygame.Rect(track.x, thumb_y, 6, thumb_h), border_radius=3)
        self.focus.draw(surf)
