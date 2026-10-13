"""Font cache keyed by (weight, size) with a pygame default-font fallback (§B3.5)."""

import pygame

from core import config

_FONTS = {}
_FALLBACK_WARNED = False


def _path(weight):
    return config.FONT_BOLD if weight == "bold" else config.FONT_REGULAR


def font(size, weight="regular"):
    """Return a cached pygame Font. weight is "regular" or "bold"."""
    global _FALLBACK_WARNED
    key = (weight, int(size))
    cached = _FONTS.get(key)
    if cached is not None:
        return cached
    if not pygame.font.get_init():
        pygame.font.init()
    try:
        f = pygame.font.Font(_path(weight), int(size))
    except (OSError, FileNotFoundError, pygame.error) as exc:
        if not _FALLBACK_WARNED:
            print("[assets] font fallback:", exc)
            _FALLBACK_WARNED = True
        f = pygame.font.Font(None, int(size))
    _FONTS[key] = f
    return f


def clear_cache():
    _FONTS.clear()
