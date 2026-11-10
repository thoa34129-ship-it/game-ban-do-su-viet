"""Widgets: Button, FocusGroup, Panel, Toasts, ProgressBar, Badge, Modal and vector icons (§B11.1, NFR-3).

Every widget works with the keyboard (FocusGroup: Tab / arrows / Enter) and with the pointer (mouse or touch,
unified by core.input). Correct/incorrect feedback always pairs an icon with text, never colour alone.
"""

import math

import pygame

from core import input as inp
from ui import text, theme


# ---------------------------------------------------------------- icons


def draw_icon(surf, kind, center, size=20, color=theme.TEXT, width=3):
    cx, cy = int(center[0]), int(center[1])
    s = size / 2.0
    if kind == "check":
        pts = [(cx - s * 0.8, cy), (cx - s * 0.2, cy + s * 0.6), (cx + s * 0.85, cy - s * 0.6)]
        pygame.draw.lines(surf, color, False, pts, width)
    elif kind == "cross":
        k = s * 0.7
        pygame.draw.line(surf, color, (cx - k, cy - k), (cx + k, cy + k), width)
        pygame.draw.line(surf, color, (cx - k, cy + k), (cx + k, cy - k), width)
    elif kind == "lock":
        body = pygame.Rect(0, 0, int(size * 0.8), int(size * 0.55))
        body.midbottom = (cx, int(cy + s * 0.8))
        pygame.draw.rect(surf, color, body, border_radius=2)
        arc = pygame.Rect(0, 0, int(size * 0.5), int(size * 0.6))
        arc.midbottom = (cx, body.top + 3)
        pygame.draw.arc(surf, color, arc, 0, math.pi, max(2, width - 1))
        pygame.draw.line(surf, color, (arc.left, arc.centery), (arc.left, body.top), max(2, width - 1))
        pygame.draw.line(surf, color, (arc.right - 1, arc.centery), (arc.right - 1, body.top), max(2, width - 1))
    elif kind in ("star", "star_empty"):
        pts = []
        for i in range(10):
            r = s if i % 2 == 0 else s * 0.45
            a = -math.pi / 2 + i * math.pi / 5
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        if kind == "star":
            pygame.draw.polygon(surf, color, pts)
        else:
            pygame.draw.polygon(surf, color, pts, 2)
    elif kind == "fragment":
        pts = [(cx, cy - s), (cx + s * 0.7, cy), (cx, cy + s), (cx - s * 0.7, cy)]
        pygame.draw.polygon(surf, color, pts)
        pygame.draw.polygon(surf, theme.SHADOW, pts, 2)
    elif kind == "unsynced":
        pygame.draw.circle(surf, color, (cx, cy), int(s), 2)
        pygame.draw.line(surf, color, (cx, cy - s * 0.5), (cx, cy + s * 0.15), 3)
        pygame.draw.circle(surf, color, (cx, int(cy + s * 0.5)), 2)
    elif kind == "info":
        pygame.draw.circle(surf, color, (cx, cy), int(s), 2)
        pygame.draw.circle(surf, color, (cx, int(cy - s * 0.45)), 2)
        pygame.draw.line(surf, color, (cx, cy - s * 0.1), (cx, cy + s * 0.55), 3)
    elif kind == "grip":
        # drag handle "≡": three short lines (the UI font has no reliable glyph)
        gap = int(round(size * 0.3))
        for k in (-1, 0, 1):
            y = cy + k * gap
            pygame.draw.line(surf, color, (cx - s, y), (cx + s, y), 2)
    elif kind == "alert":
        # "!" (attempted location "Chưa đủ chứng cứ"): a bar and a dot, no outline
        pygame.draw.line(surf, color, (cx, cy - s * 0.85), (cx, cy + s * 0.3), max(2, width))
        pygame.draw.circle(surf, color, (cx, int(cy + s * 0.72)), max(2, width // 2 + 1))


# ---------------------------------------------------------------- button


class Button:
    def __init__(self, rect, label, action=None, enabled=True, primary=False, size=theme.FONT_BODY, icon=None,
                 tooltip=None):
        self.rect = pygame.Rect(rect)
        self.label = label
        self.action = action
        self.enabled = enabled
        self.primary = primary
        self.size = size
        self.icon = icon
        self.tooltip = tooltip
        self.hovered = False
        self._pressed = False
        self.selected = False   # e.g. a chosen option

    def activate(self):
        if self.enabled and self.action is not None:
            self.action()
            return True
        return False

    def handle(self, ev):
        """Pointer handling. Returns True if the event was consumed by this button."""
        if not ev.is_pointer:
            return False
        inside = self.rect.collidepoint(ev.pos)
        if ev.kind == inp.POINTER_MOVE:
            self.hovered = inside
            return False
        if ev.kind == inp.POINTER_DOWN:
            self._pressed = inside
            return inside
        if ev.kind == inp.POINTER_UP:
            was = self._pressed
            self._pressed = False
            if inside and was:
                if self.enabled:
                    self.activate()
                return True
            return inside
        return False

    def cancel_press(self):
        """Forget a pointer press (e.g. it became a scroll drag), so the release does not activate the button."""
        self._pressed = False

    def draw(self, surf, focused=False):
        if not self.enabled:
            bg, fg = theme.BUTTON_DISABLED, theme.TEXT_DISABLED
        elif self.primary or self.selected:
            bg, fg = theme.ACCENT, theme.TEXT_DARK
        else:
            bg, fg = (theme.BUTTON_HOVER if self.hovered else theme.BUTTON), theme.TEXT
        pygame.draw.rect(surf, theme.SHADOW, self.rect.move(0, 3), border_radius=theme.RADIUS)
        pygame.draw.rect(surf, bg, self.rect, border_radius=theme.RADIUS)
        pygame.draw.rect(surf, theme.BORDER, self.rect, 1, border_radius=theme.RADIUS)
        if focused:
            pygame.draw.rect(surf, theme.FOCUS, self.rect.inflate(8, 8), 3, border_radius=theme.RADIUS + 4)
        pad = 12
        avail = self.rect.w - 2 * pad - (28 if self.icon else 0)
        size = self.size
        lines = text.wrap(self.label, size, avail)
        lh = text.line_height(size)
        while len(lines) * lh > self.rect.h - 6 and size > theme.FONT_SMALL:
            size -= 2
            lines = text.wrap(self.label, size, avail)
            lh = text.line_height(size)
        total = len(lines) * lh
        y = self.rect.centery - total // 2
        x_icon = 0
        if self.icon:
            widths = [text.text_width(line, size) for line in lines] or [0]
            x_icon = self.rect.centerx - (max(widths) + 28) // 2 + 10
            draw_icon(surf, self.icon, (x_icon, self.rect.centery), 20, fg)
        for line in lines:
            img = text.render(line, size, fg)
            if self.icon:
                surf.blit(img, (x_icon + 18, y))
            else:
                surf.blit(img, (self.rect.centerx - img.get_width() // 2, y))
            y += lh


class FocusGroup:
    """Keyboard focus over a list of buttons. `prev_keys`/`next_keys` are action names."""

    def __init__(self, buttons=None, next_keys=("tab", "down"), prev_keys=("tab_prev", "up")):
        self.buttons = list(buttons or [])
        self.index = 0
        self.next_keys = next_keys
        self.prev_keys = prev_keys
        self._skip_disabled()

    def set_buttons(self, buttons, keep_index=True):
        self.buttons = list(buttons)
        if not keep_index:
            self.index = 0
        self.index = min(self.index, max(0, len(self.buttons) - 1))
        self._skip_disabled()

    def _skip_disabled(self, step=1):
        n = len(self.buttons)
        for _ in range(n):
            if self.buttons[self.index].enabled:
                return
            self.index = (self.index + step) % n

    @property
    def focused(self):
        return self.buttons[self.index] if self.buttons else None

    def move(self, step):
        if not self.buttons:
            return
        self.index = (self.index + step) % len(self.buttons)
        self._skip_disabled(step)

    def handle(self, ev):
        if ev.is_pointer:
            for i, b in enumerate(self.buttons):
                if b.handle(ev):
                    if ev.kind == inp.POINTER_DOWN and b.enabled:
                        self.index = i
                    return True
            return False
        if ev.kind != inp.KEY_DOWN or not self.buttons:
            return False
        if any(ev.is_(k) for k in self.next_keys):
            self.move(1)
            return True
        if any(ev.is_(k) for k in self.prev_keys):
            self.move(-1)
            return True
        if ev.is_("confirm"):
            return self.focused.activate() or True
        return False

    def draw(self, surf, show_focus=True):
        for i, b in enumerate(self.buttons):
            b.draw(surf, focused=show_focus and i == self.index)


# ---------------------------------------------------------------- panels and indicators


def draw_panel(surf, rect, title=None, color=theme.PANEL, border=theme.BORDER, title_size=theme.FONT_HEADING):
    rect = pygame.Rect(rect)
    pygame.draw.rect(surf, theme.SHADOW, rect.move(0, 4), border_radius=theme.RADIUS)
    pygame.draw.rect(surf, color, rect, border_radius=theme.RADIUS)
    pygame.draw.rect(surf, border, rect, 2, border_radius=theme.RADIUS)
    if title:
        text.draw(surf, title, (rect.x + theme.PAD, rect.y + 10), title_size, theme.ACCENT, "bold")
    return rect


class Panel:
    def __init__(self, rect, title=None):
        self.rect = pygame.Rect(rect)
        self.title = title

    def draw(self, surf):
        return draw_panel(surf, self.rect, self.title)


class ProgressBar:
    def __init__(self, rect):
        self.rect = pygame.Rect(rect)

    def draw(self, surf, value):
        value = max(0.0, min(1.0, float(value)))
        pygame.draw.rect(surf, theme.BG_DEEP, self.rect, border_radius=6)
        inner = self.rect.inflate(-4, -4)
        inner.w = int(inner.w * value)
        if inner.w > 0:
            pygame.draw.rect(surf, theme.ACCENT, inner, border_radius=5)
        pygame.draw.rect(surf, theme.BORDER, self.rect, 2, border_radius=6)


def draw_badge(surf, label, pos, anchor="topright", size=theme.FONT_SMALL, color=theme.PANEL_LIGHT, fg=theme.TEXT):
    img = text.render(label, size, fg, "bold")
    rect = img.get_rect()
    rect.inflate_ip(24, 10)
    setattr(rect, anchor, (int(pos[0]), int(pos[1])))
    pygame.draw.rect(surf, color, rect, border_radius=rect.h // 2)
    pygame.draw.rect(surf, theme.ACCENT, rect, 2, border_radius=rect.h // 2)
    surf.blit(img, img.get_rect(center=rect.center))
    return rect


class Badge:
    def __init__(self, label, pos, anchor="topright"):
        self.label = label
        self.pos = pos
        self.anchor = anchor

    def draw(self, surf):
        return draw_badge(surf, self.label, self.pos, self.anchor)


def draw_tooltip(surf, label, pos):
    img = text.render(label, theme.FONT_SMALL, theme.TEXT)
    rect = img.get_rect()
    rect.inflate_ip(16, 8)
    rect.midbottom = (int(pos[0]), int(pos[1]))
    rect.clamp_ip(surf.get_rect())
    pygame.draw.rect(surf, theme.BG_DEEP, rect, border_radius=6)
    pygame.draw.rect(surf, theme.BORDER, rect, 1, border_radius=6)
    surf.blit(img, img.get_rect(center=rect.center))


class Toasts:
    """Short messages at the top centre; identical consecutive messages are merged."""

    DURATION = 2.8
    MAX_VISIBLE = 3

    def __init__(self):
        self.items = []  # [text, seconds_left]

    def push(self, message, duration=DURATION):
        if self.items and self.items[-1][0] == message:
            self.items[-1][1] = duration
            return
        self.items.append([message, duration])

    @property
    def texts(self):
        return [t for t, _ in self.items]

    def update(self, dt):
        for item in self.items:
            item[1] -= dt
        self.items = [i for i in self.items if i[1] > 0]

    def draw(self, surf):
        y = 72
        for message, left in self.items[-self.MAX_VISIBLE:]:
            lines = text.wrap(message, theme.FONT_BODY, 760)
            lh = text.line_height(theme.FONT_BODY)
            rect = pygame.Rect(0, 0, 40 + max(text.text_width(line) for line in lines), 16 + lh * len(lines))
            rect.midtop = (surf.get_width() // 2, y)
            pygame.draw.rect(surf, theme.BG_DEEP, rect, border_radius=10)
            pygame.draw.rect(surf, theme.ACCENT, rect, 2, border_radius=10)
            ty = rect.y + 8
            for line in lines:
                text.draw(surf, line, (rect.centerx, ty), theme.FONT_BODY, theme.TEXT, anchor="midtop")
                ty += lh
            y = rect.bottom + 8


# ---------------------------------------------------------------- modal


class Modal:
    """Blocking dialog: consumes every event. buttons = [(label, callback)]; `cancel` = index used for Esc."""

    def __init__(self, title, message, buttons, cancel=None, width=720):
        self.title = title
        self.message = message
        self.cancel = cancel
        self.width = width
        self.open = True
        lines = text.wrap(message, theme.FONT_BODY, width - 2 * theme.PAD - 16)
        h = 70 + len(lines) * (text.line_height(theme.FONT_BODY) + 2) + 100
        self.rect = pygame.Rect(0, 0, width, h)
        self.rect.center = (640, 360)
        bw = min(280, (width - 2 * theme.PAD - 16 * (len(buttons) - 1)) // max(1, len(buttons)))
        total = bw * len(buttons) + 16 * (len(buttons) - 1)
        x = self.rect.centerx - total // 2
        self.buttons = []
        for i, (label, cb) in enumerate(buttons):
            self.buttons.append(Button((x, self.rect.bottom - 72, bw, 52), label, self._wrap(cb), primary=(i == 0)))
            x += bw + 16
        self.focus = FocusGroup(self.buttons, next_keys=("tab", "right", "down"), prev_keys=("tab_prev", "left", "up"))

    def _wrap(self, cb):
        def run():
            self.open = False
            if cb is not None:
                cb()
        return run

    def handle(self, ev):
        if ev.kind == inp.KEY_DOWN and ev.is_("back") and self.cancel is not None:
            self.buttons[self.cancel].activate()
            return True
        self.focus.handle(ev)
        return True

    def draw(self, surf):
        overlay = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
        overlay.fill(theme.OVERLAY)
        surf.blit(overlay, (0, 0))
        draw_panel(surf, self.rect, self.title)
        text.draw_wrapped(surf, self.message, pygame.Rect(self.rect.x + theme.PAD + 8, self.rect.y + 60,
                                                          self.rect.w - 2 * theme.PAD - 16, self.rect.h - 140))
        self.focus.draw(surf)
