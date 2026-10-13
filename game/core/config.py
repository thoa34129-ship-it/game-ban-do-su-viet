"""Global constants (§B3.3, §B3.4). Pure module: no pygame import."""

import os
import sys

IS_WEB = sys.platform == "emscripten"

SCREEN_W = 1280
SCREEN_H = 720
SCREEN_SIZE = (SCREEN_W, SCREEN_H)
FPS = 60
DT_CAP = 0.05

TITLE = "Bản đồ Sử Việt"
SUBTITLE = "Hành trình điều tra lịch sử"

# Asset paths, relative to game/ (§B3.7).
FONT_REGULAR = "assets/fonts/BeVietnamPro-Regular.ttf"
FONT_BOLD = "assets/fonts/BeVietnamPro-Bold.ttf"
SFX_DIR = "assets/sfx"
SFX_NAMES = ("click", "correct", "wrong", "fragment", "footstep")
BUNDLE_PATH = "assets/data/content_bundle.json"
MAP_PATH = "assets/data/vietnam_map.json"
IMG_DIR = "assets/img"
IMAGES_PATH = "assets/data/images.json"
# Images with an unclear license (license_status "unclear") are shown unless BANDO_HIDE_UNCLEAR_IMAGES=1
# (desktop); hidden ones fall back to the drawn placeholder exactly like a missing image.
SHOW_UNCLEAR_IMAGES = os.environ.get("BANDO_HIDE_UNCLEAR_IMAGES") != "1"

# Palette (ui/theme.py builds on these). Text on BG_DARK is ≥ 4.5:1 (NFR-3).
BG_DARK = (27, 42, 58)        # #1b2a3a
PANEL = (36, 54, 74)
ACCENT = (224, 184, 74)       # #e0b84a
TEXT = (255, 255, 255)
TEXT_MUTED = (200, 210, 222)
SUCCESS = (92, 184, 120)
DANGER = (226, 104, 96)
SEA_TOP = (36, 86, 128)
SEA_BOTTOM = (22, 60, 98)
LAND = (196, 178, 128)
LAND_COAST = (128, 108, 70)

# Sizes
MIN_TEXT_PX = 18
FONT_SMALL = 18
FONT_BODY = 22
FONT_TITLE = 36

# Network / timing
REQUEST_TIMEOUT_S = 8.0
BOOT_TIMEOUT_S = 10.0
