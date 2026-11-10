"""Text helpers (§B3.5): word wrap (pygame has no multiline render) and a render cache."""

import pygame

from core import assets
from ui import theme

_RENDER = {}
_WRAP = {}
_CACHE_MAX = 800


def _remember(cache, key, value):
    if len(cache) >= _CACHE_MAX:
        cache.clear()
    cache[key] = value
    return value


def font(size, weight="regular"):
    return assets.font(max(theme.FONT_SMALL, int(size)), weight)


def render(text, size=theme.FONT_BODY, color=theme.TEXT, weight="regular"):
    key = (text, int(size), tuple(color), weight)
    surf = _RENDER.get(key)
    if surf is None:
        surf = _remember(_RENDER, key, font(size, weight).render(text, True, color))
    return surf


def line_height(size=theme.FONT_BODY, weight="regular"):
    return font(size, weight).get_linesize()


def text_width(text, size=theme.FONT_BODY, weight="regular"):
    return font(size, weight).size(text)[0]


def ellipsize(text, width, size=theme.FONT_BODY, weight="regular", mark="…"):
    """`text` unchanged if it fits in `width` px, else cut at the end and ended with `mark` so it fits."""
    f = font(size, weight)
    if f.size(text)[0] <= width:
        return text
    cut = len(text)
    while cut > 0 and f.size(text[:cut].rstrip() + mark)[0] > width:
        cut -= 1
    return text[:cut].rstrip() + mark


def _break_word(f, word, width):
    parts = []
    while len(word) > 1 and f.size(word)[0] > width:
        i = len(word) - 1
        while i > 1 and f.size(word[:i])[0] > width:
            i -= 1
        parts.append(word[:i])
        word = word[i:]
    return parts, word


def wrap(text, size=theme.FONT_BODY, width=400, weight="regular"):
    """Lines that fit in `width` px; '\\n' starts a new paragraph; over-long words are split."""
    key = (text, int(size), int(width), weight)
    cached = _WRAP.get(key)
    if cached is not None:
        return cached
    f = font(size, weight)
    lines = []
    for para in str(text).split("\n"):
        cur = ""
        for word in para.split(" "):
            cand = word if not cur else cur + " " + word
            if f.size(cand)[0] <= width:
                cur = cand
                continue
            if cur:
                lines.append(cur)
            parts, word = _break_word(f, word, width)
            lines.extend(parts)
            cur = word
        lines.append(cur)
    return _remember(_WRAP, key, lines)


def wrapped_height(text, size=theme.FONT_BODY, width=400, weight="regular", spacing=2):
    return len(wrap(text, size, width, weight)) * (line_height(size, weight) + spacing)


def draw(surf, text, pos, size=theme.FONT_BODY, color=theme.TEXT, weight="regular", anchor="topleft"):
    img = render(text, size, color, weight)
    rect = img.get_rect(**{anchor: (int(pos[0]), int(pos[1]))})
    surf.blit(img, rect)
    return rect


def draw_outlined(surf, text, pos, size=theme.FONT_BODY, color=theme.MAP_LABEL, outline=theme.MAP_LABEL_OUTLINE,
                  weight="regular", anchor="center", width=2):
    """Text with a dark outline so it stays readable on any map background."""
    back = render(text, size, outline, weight)
    rect = back.get_rect(**{anchor: (int(pos[0]), int(pos[1]))})
    for dx in range(-width, width + 1):
        for dy in range(-width, width + 1):
            if dx or dy:
                surf.blit(back, rect.move(dx, dy))
    surf.blit(render(text, size, color, weight), rect)
    return rect


def draw_wrapped(surf, text, rect, size=theme.FONT_BODY, color=theme.TEXT, weight="regular", scroll=0,
                 spacing=2, align="left"):
    """Draw wrapped text clipped to `rect`, scrolled up by `scroll` px. Returns the full text height."""
    rect = pygame.Rect(rect)
    lh = line_height(size, weight) + spacing
    lines = wrap(text, size, rect.w, weight)
    old_clip = surf.get_clip()
    surf.set_clip(rect.clip(old_clip) if old_clip else rect)
    y = rect.y - int(scroll)
    for line in lines:
        if y + lh >= rect.y and y <= rect.bottom and line:
            img = render(line, size, color, weight)
            if align == "center":
                surf.blit(img, (rect.centerx - img.get_width() // 2, y))
            else:
                surf.blit(img, (rect.x, y))
        y += lh
    surf.set_clip(old_clip)
    return len(lines) * lh


def clear_cache():
    _RENDER.clear()
    _WRAP.clear()
