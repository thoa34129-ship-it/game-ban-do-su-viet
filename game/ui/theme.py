"""Theme: colours and sizes for the in-game UI (NFR-3).

Every text/background pair listed in TEXT_PAIRS has a contrast ratio >= 4.5:1 (checked by
tests/test_scene_smoke.py::test_theme_contrast). Text is never smaller than 18 px at 1280x720.
"""

from core import config

BG = config.BG_DARK
BG_DEEP = (18, 29, 41)
PANEL = config.PANEL
PANEL_LIGHT = (48, 70, 94)
BORDER = (96, 124, 154)
ACCENT = config.ACCENT
TEXT = config.TEXT
TEXT_MUTED = config.TEXT_MUTED
TEXT_DARK = (20, 28, 38)          # on ACCENT / light surfaces
SUCCESS = config.SUCCESS
SUCCESS_TEXT = (130, 214, 150)
DANGER = config.DANGER
DANGER_TEXT = (244, 150, 140)
BUTTON = (58, 86, 116)
BUTTON_HOVER = (74, 106, 140)
BUTTON_DISABLED = (44, 60, 78)
TEXT_DISABLED = (176, 186, 198)
FOCUS = (255, 226, 140)
OVERLAY = (0, 0, 0, 160)
BG_IMAGE_OVERLAY = (*BG, 220)     # over quest background photos: header text stays >= 4.5:1 even on white
LOCKED = (138, 146, 156)
SHADOW = (12, 18, 26)
# "Chưa đủ chứng cứ" (attempted location): orange marker + "!" icon, never colour alone
ATTEMPT = (236, 134, 52)
ATTEMPT_TEXT = (255, 178, 110)    # orange text on panels

# Map label colours
MAP_LABEL = (255, 255, 255)
MAP_LABEL_OUTLINE = (16, 34, 54)
NEIGHBOR_LAND = (186, 178, 158)
NEIGHBOR_TEXT = (52, 52, 56)

FONT_SMALL = config.FONT_SMALL     # 18
FONT_BODY = config.FONT_BODY       # 22
FONT_HEADING = 28
FONT_TITLE = config.FONT_TITLE     # 36
FONT_HUGE = 56

PAD = 16
RADIUS = 10

TEXT_PAIRS = [
    (TEXT, BG),
    (TEXT_MUTED, BG),
    (ACCENT, BG),
    (TEXT, PANEL),
    (TEXT_MUTED, PANEL),
    (ACCENT, PANEL),
    (SUCCESS_TEXT, PANEL),
    (DANGER_TEXT, PANEL),
    (TEXT, PANEL_LIGHT),
    (ACCENT, PANEL_LIGHT),            # event card dates (quest cards, Hồ sơ điều tra)
    (TEXT, BUTTON),
    (TEXT, BUTTON_HOVER),
    (TEXT_DARK, ACCENT),
    (TEXT_DARK, ATTEMPT),
    (ATTEMPT_TEXT, PANEL),
    (ATTEMPT_TEXT, BG),
    (TEXT_DISABLED, BUTTON_DISABLED),
    (NEIGHBOR_TEXT, NEIGHBOR_LAND),
]


def _channel(c):
    c = c / 255.0
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def luminance(rgb):
    r, g, b = rgb[:3]
    return 0.2126 * _channel(r) + 0.7152 * _channel(g) + 0.0722 * _channel(b)


def contrast(a, b):
    la, lb = luminance(a), luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)
