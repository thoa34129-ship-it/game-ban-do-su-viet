"""Map sprites: small chibi characters for the world map, drawn by code (original art, no image files).

The NPC sprites use the same appearance values and the same colour tables as the dialogue portraits
(ui/npc_portrait.py: CHOICES, CLOTH, HAIR, HEAD_CLOTH, the named accessory colours and the skin tone seeded by the
NPC name), so a character on the map looks like its portrait: same hat or head cloth, outfit, colours, beard and
accessory. The player is a fixed "nhà sử học trẻ" look (PLAYER_LOOK): indigo short jacket, deep-red head cloth and
a satchel with a scroll, details that no NPC has.

Every frame is drawn once in design units (FRAME_W x FRAME_H, feet at FEET) at SUPERSAMPLE x, outlined, smooth-scaled
down and cached per (look, direction, pose, frame, scale); the map only blits cached surfaces. Rendering is lazy (on
first use), synchronous and cheap, so it runs in the single-threaded web build too. frame() never raises: on a
failure it caches a plain fallback figure and records the error in `last_error`.

Directions: "down" (facing the viewer), "up" (back view), "left" (profile) and "right" (= "left" mirrored).
Poses: "walk" (4 frames: step A, pass, step B, pass; the caller picks the frame from the distance walked) and
"idle" (4 frames of a 1-unit breathing bob; the caller picks the frame from the elapsed time).
"""

import math

import pygame

from ui import npc_portrait as P
from ui.npc_portrait import _Pen, _arc, _dark, _light, _mix

FRAME_W, FRAME_H = 34, 44        # design units == px at scale 1.0 (map scale)
FEET = (17.0, 42.0)              # anchor (feet centre) in design units
DIRECTIONS = ("down", "left", "right", "up")
WALK_FRAMES = 4                  # 0 step A, 1 pass, 2 step B, 3 pass
IDLE_FRAMES = 4                  # breathing: upper body offset 0, -0.5, -1, -0.5 design units
POSES = ("walk", "idle")
IDLE_PERIOD = 1.6                # s, player; NPCs use 1.5-2.1 s seeded by name (world/npcs.py)
STRIDE_PX = 30.0                 # world px walked per walk frame (~8.7 frames/s at the player's 260 px/s)
SUPERSAMPLE = 3
FACING_HYSTERESIS = 1.25
CHOICES = P.CHOICES              # the same object as the portrait module

OUTLINE = (30, 22, 16)
TROUSERS = (46, 46, 54)
SKIRT = (40, 36, 40)
EYE = (40, 30, 24)
PIN = (196, 160, 92)
LOG_END = (214, 182, 128)
TASSEL = (178, 50, 42)
SCABBARD = (60, 44, 34)
SILHOUETTE = (34, 40, 52, 150)
SILHOUETTE_EDGE = (150, 160, 176, 170)
SHADOW = (16, 20, 18, 90)

PLAYER_LOOK = {"age": "young", "gender": "male", "hair": "den", "beard": "none", "headwear": "khan_quan",
               "outfit": "ao_ngan", "outfit_color": "cham", "accessory": "none"}
PLAYER_SKIN = P.SKIN[1]
PLAYER_EXTRAS = (("head_cloth", "do_tram"), ("satchel", True))

IDLE_BOB = (0.0, -0.5, -1.0, -0.5)
WALK_BOB = (0.0, -1.0, 0.0, -1.0)
HEAD_CY = 14.0
HIP_Y = 33.5
TORSO_TOP = 22.3
HAND_FRONT = (26.8, 30.4)        # right hand holding an accessory, front view
HAND_SIDE = (12.8, 30.4)         # near hand, side view (small items, held forward)
HAND_SIDE_BACK = (20.6, 30.0)    # far hand, side view (poles carried behind the body)

_CACHE = {}
_CACHE_MAX = 512
last_error = None


# ---------------------------------------------------------------- pure helpers


def facing_for(dx, dy, current=None):
    """Facing for a movement (dx, dy). Keeps the current axis while the other one is not clearly dominant
    (FACING_HYSTERESIS), so diagonals and near-45 degree path segments do not flicker; ties go vertical."""
    ax, ay = abs(dx), abs(dy)
    if ax < 1e-6 and ay < 1e-6:
        return current or "down"
    if current in ("left", "right") and ax * FACING_HYSTERESIS >= ay:
        horizontal = True
    elif current in ("up", "down") and ay * FACING_HYSTERESIS >= ax:
        horizontal = False
    else:
        horizontal = ax > ay
    if horizontal:
        return "right" if dx > 0 else "left"
    return "down" if dy > 0 else "up"


def walk_index(walk_dist):
    return int(max(0.0, walk_dist) / STRIDE_PX) % WALK_FRAMES


def idle_index(t, period=IDLE_PERIOD, phase=0.0):
    return min(IDLE_FRAMES - 1, int(((t + phase) / period % 1.0) * IDLE_FRAMES))


def look_key(look, skin, extras=()):
    return (tuple(sorted(dict(look).items())), tuple(skin), tuple(extras))


def npc_key(npc):
    look, skin = P.look_and_skin(getattr(npc, "name", ""), getattr(npc, "title", ""),
                                 tuple(getattr(npc, "appearance", ()) or ()))
    return look_key(look, skin)


PLAYER_KEY = look_key(PLAYER_LOOK, PLAYER_SKIN, PLAYER_EXTRAS)


def palette(key):
    look, skin, extras = dict(key[0]), tuple(key[1]), dict(key[2])
    cloth = P.CLOTH[look["outfit_color"]]
    return {
        "skin": skin,
        "hair": P.HAIR[look["hair"]],
        "cloth": cloth,
        "cloth_dark": _dark(cloth, 0.2),
        "trim": _dark(cloth, 0.32),
        "head_cloth": P.HEAD_CLOTH[extras.get("head_cloth", look["outfit_color"])],
        "straw": P.STRAW,
        "wood": P.WOOD,
        "steel": P.STEEL,
        "leather": _mix(cloth, P.LEATHER, 0.65),
        "yem": P.YEM_OLD if look["age"] == "old" else P.YEM,
        "trousers": TROUSERS,
        "skirt": SKIRT,
        "eye": EYE,
    }


# ---------------------------------------------------------------- drawing in design units


class _T:
    """A _Pen with an offset and an optional mirror around the frame centre (the back view)."""

    def __init__(self, pen, ox=0.0, oy=0.0, mirror=False):
        self.pen, self.ox, self.oy, self.mirror = pen, ox, oy, mirror

    def shift(self, dx, dy):
        return _T(self.pen, self.ox + (-dx if self.mirror else dx), self.oy + dy, self.mirror)

    def p(self, pt):
        x = FRAME_W - pt[0] if self.mirror else pt[0]
        return (x + self.ox, pt[1] + self.oy)

    def poly(self, color, pts, width=0):
        self.pen.poly(color, [self.p(q) for q in pts], width)

    def ellipse(self, color, cx, cy, rx, ry, width=0):
        x, y = self.p((cx, cy))
        self.pen.ellipse(color, x, y, rx, ry, width)

    def circle(self, color, cx, cy, r, width=0):
        self.ellipse(color, cx, cy, r, r, width)

    def line(self, color, a, b, width=1.0):
        self.pen.line(color, self.p(a), self.p(b), width)

    def lines(self, color, pts, width=1.0):
        for a, b in zip(pts, pts[1:]):
            self.line(color, a, b, width)

    def rect(self, color, x, y, w, h):
        self.poly(color, [(x, y), (x + w, y), (x + w, y + h), (x, y + h)])


AGE = {
    "young": {"head_r": 9.3, "drop": 0.0, "stoop": 0.0},
    "adult": {"head_r": 8.8, "drop": 0.0, "stoop": 0.0},
    "old": {"head_r": 8.8, "drop": 0.8, "stoop": 1.0},
}
GENDER = {
    "male": {"shoulder": 7.8, "blush": 0.14},
    "female": {"shoulder": 7.2, "blush": 0.32},
}


def _geom(look, pose, index):
    a, s = AGE[look["age"]], GENDER[look["gender"]]
    if pose == "walk":
        i = index % WALK_FRAMES
        bob, step = WALK_BOB[i], i
    else:
        bob, step = IDLE_BOB[index % IDLE_FRAMES], None
    return {"r": a["head_r"], "cy": HEAD_CY + a["drop"], "stoop": a["stoop"], "sw": s["shoulder"],
            "blush": s["blush"], "bob": bob, "step": step}


def _long_hair(look):
    return look["gender"] == "female" and look["headwear"] in ("none", "bui_toc", "non_la")


# ---------------------------------------------------------------- outfits (torso details)


def _outfit_ao_nau(t, pal, look, view, l, r, top, hem, flare):
    cloth, trim = pal["cloth"], pal["trim"]
    if view == "front":
        t.poly(_mix(cloth, (236, 222, 196), 0.45), [(14.6, top), (19.4, top), (17.0, top + 3.6)])
        t.line(trim, (14.4, top + 0.2), (21.4, top + 7.4), 1.0)
        t.line(_dark(cloth, 0.2), (l + 0.4, hem - 4.6), (r - 0.4, hem - 4.6), 0.6)
    else:
        t.line(trim, (l + 0.9, top + 0.3), (l + 2.6, top + 6.8), 1.0)


def _outfit_ao_ngan(t, pal, look, view, l, r, top, hem, flare):
    trim = pal["trim"]
    if view == "front":
        t.poly(_dark(pal["skin"], 0.06), [(15.0, top), (19.0, top), (17.8, top + 2.2), (16.2, top + 2.2)])
        t.line(trim, (17.0, top + 2.2), (17.0, hem), 0.8)
        for y in (top + 4.4, top + 7.2):
            t.line(trim, (15.8, y), (18.2, y), 0.8)
    else:
        t.line(trim, (l + 1.0, top + 0.4), (l + 0.8, hem), 0.8)
        for y in (top + 4.4, top + 7.2):
            t.line(trim, (l + 0.6, y), (l + 2.6, y), 0.8)


def _outfit_ao_dai(t, pal, look, view, l, r, top, hem, flare):
    if view == "front":
        t.poly(P.AO_DAI_INNER, [(14.4, top), (19.6, top), (17.0, top + 3.6)])
        t.line((236, 230, 214), (14.2, top + 0.2), (22.0, top + 9.4), 1.1)
        t.line(_dark(pal["cloth"], 0.2), (22.0, top + 9.4), (22.8, hem - 0.4), 0.6)
    else:
        t.poly(P.AO_DAI_INNER, [(l + 0.5, top), (l + 3.8, top), (l + 1.4, top + 3.4)])
        t.line(_dark(pal["cloth"], 0.2), (l + 1.4, top + 3.4), (l + 0.4, hem - 0.4), 0.6)


def _outfit_ao_giap(t, pal, look, view, l, r, top, hem, flare):
    leather = pal["leather"]
    rivet = _light(leather, 0.35)
    if view == "front":
        vl, vr = l + 1.3, r - 1.3
        pads = (l + 0.8, r - 0.8)
    else:
        vl, vr = l + 0.6, r - 0.4
        pads = (17.6,)
    vb = hem - 1.2
    t.poly(leather, [(vl, top + 0.3), (vr, top + 0.3), (vr + 0.7, vb), (vl - 0.7, vb)])
    t.line(_dark(leather, 0.35), (vl - 0.7, vb), (vr + 0.7, vb), 0.6)
    row = 0
    y = top + 2.6
    while y < vb - 0.8:
        x = vl + 1.4 + (1.2 if row % 2 else 0.0)
        while x < vr - 0.8:
            t.circle(rivet, x, y, 0.5)
            x += 2.4
        y += 2.4
        row += 1
    for px in pads:
        t.ellipse(_dark(leather, 0.25), px, top + 1.5, 2.7, 1.9)
        t.ellipse(leather, px, top + 1.2, 2.3, 1.5)


def _outfit_ao_tu_than(t, pal, look, view, l, r, top, hem, flare):
    trim, yem = pal["trim"], pal["yem"]
    if view == "front":
        t.poly(_dark(pal["skin"], 0.05), [(14.4, top), (19.6, top), (19.4, top + 2.2), (14.6, top + 2.2)])
        t.poly(yem, [(14.6, top + 2.0), (19.4, top + 2.0), (18.4, hem), (15.6, hem)])
        t.line(trim, (13.0, top + 0.8), (11.4, hem), 0.9)
        t.line(trim, (21.0, top + 0.8), (22.6, hem), 0.9)
        t.line(_dark(pal["cloth"], 0.2), (l + 0.6, top + 9.2), (r - 0.6, top + 9.2), 0.6)
    else:
        t.poly(yem, [(l + 0.3, top + 2.0), (l + 2.4, top + 2.0), (l + 1.8 - flare * 0.6, hem),
                     (l - flare * 0.6 + 0.2, hem)])
        t.line(trim, (l + 3.4, top + 0.8), (l + 3.0 - flare * 0.4, hem), 0.9)


# name -> (hem y, hem flare, detail drawer)
OUTFITS = {
    "ao_nau": (35.0, 0.8, _outfit_ao_nau),
    "ao_ngan": (32.6, 0.3, _outfit_ao_ngan),
    "ao_dai": (40.0, 2.0, _outfit_ao_dai),
    "ao_giap": (34.6, 0.8, _outfit_ao_giap),
    "ao_tu_than": (39.5, 1.8, _outfit_ao_tu_than),
}


def _torso(t, pal, g, look, view):
    hem, flare, detail = OUTFITS[look["outfit"]]
    cloth, dark = pal["cloth"], pal["cloth_dark"]
    top = TORSO_TOP
    if view == "front":
        l, r = 17.0 - g["sw"], 17.0 + g["sw"]
        t.poly(cloth, [(l + 0.6, top), (r - 0.6, top), (r + flare, hem), (l - flare, hem)])
        t.circle(cloth, l + 1.7, top + 1.5, 1.9)
        t.circle(cloth, r - 1.7, top + 1.5, 1.9)
        t.poly(dark, [(r - 1.6, top + 1.4), (r - 0.3, top + 1.4), (r + flare, hem), (r + flare - 1.9, hem)])
    else:
        l, r = 12.4, 21.6
        t.poly(cloth, [(l + 0.4, top), (r - 0.4, top), (r + flare * 0.6, hem), (l - flare * 0.6, hem)])
        t.circle(cloth, 17.0, top + 1.6, 2.6)
        t.poly(dark, [(r - 1.8, top + 0.6), (r - 0.4, top), (r + flare * 0.6, hem), (r + flare * 0.6 - 2.0, hem)])
    t.line(_dark(cloth, 0.28), (l - flare * (1.0 if view == "front" else 0.6), hem - 0.3),
           (r + flare * (1.0 if view == "front" else 0.6), hem - 0.3), 0.6)
    detail(t, pal, look, view, l, r, top, hem, flare)


# ---------------------------------------------------------------- legs, arms, satchel


def _feet_color(pal):
    return _dark(pal["skin"], 0.12)


def _legs_front(t, pal, g, look):
    step = g["step"]
    lift = ((2.0, 0.0), (0.0, 0.0), (0.0, 2.0), (0.0, 0.0))[step] if step is not None else (0.0, 0.0)
    hip = HIP_Y + g["bob"]
    skirt = look["outfit"] == "ao_tu_than"
    if skirt:
        t.poly(pal["skirt"], [(10.6, hip - 2.0), (23.4, hip - 2.0), (24.0, 40.8), (10.0, 40.8)])
    for side, lf in ((-1, lift[0]), (1, lift[1])):
        x = 17.0 + side * 2.6
        fy = FEET[1] - lf
        if not skirt:
            t.rect(pal["trousers"], x - 2.1, hip - 1.0, 4.2, fy - hip)
        t.ellipse(_feet_color(pal), x + side * 0.3, fy - 0.6, 2.3, 1.2)


def _legs_side(t, pal, g, look):
    step = g["step"]
    off = (-3.0, 0.0, 3.0, 0.0)[step] if step is not None else 0.0   # near foot, negative = forward
    hip = HIP_Y + g["bob"]
    skirt = look["outfit"] == "ao_tu_than"
    if skirt:
        t.poly(pal["skirt"], [(12.6, hip - 2.0), (21.4, hip - 2.0), (22.6, 40.8), (11.4, 40.8)])
    legs = (("far", 18.2, -off, 1.2 if step == 1 else 0.0, _dark(pal["trousers"], 0.3)),
            ("near", 16.2, off, 1.2 if step == 3 else 0.0, pal["trousers"]))
    for name, base, dx, lift, col in legs:
        fx, fy = base + dx, FEET[1] - lift
        if not skirt:
            t.line(col, (base, hip), (fx, fy - 1.0), 3.8)
        foot = _feet_color(pal) if name == "near" else _dark(_feet_color(pal), 0.2)
        t.ellipse(foot, fx - 0.9, fy - 0.5, 2.2, 1.1)


def _sleeve(look, pal):
    width = 4.2 if look["outfit"] in ("ao_dai", "ao_tu_than") else 3.0
    return pal["cloth_dark"], width


def _arm(t, pal, look, shoulder, hand, color=None):
    sleeve, width = _sleeve(look, pal)
    t.line(color or sleeve, shoulder, (hand[0] + (shoulder[0] - hand[0]) * 0.12, hand[1] - 1.5), width)
    t.circle(pal["skin"], hand[0], hand[1] - 0.2, 1.45)


def _arms_front(t, pal, g, look, hold):
    step = g["step"]
    s = (1.4, 0.0, -1.4, 0.0)[step] if step is not None else 0.0
    sw = g["sw"]
    for side in (-1, 1):
        shoulder = (17.0 + side * (sw - 0.6), 23.2)
        if side == 1 and hold:
            hand = HAND_FRONT
        else:
            hand = (17.0 + side * (sw + 1.4), 30.2 + side * s)
        _arm(t, pal, look, shoulder, hand)


def _satchel(t, pal, view):
    bag = P.CLOTH["vang_dat"]
    strap = _dark(bag, 0.35)
    if view == "front":
        t.line(strap, (11.4, 22.8), (21.6, 31.0), 0.9)
        t.ellipse(P.CLOTH["trang_nga"], 21.0, 29.6, 0.9, 1.5)
        t.poly(bag, [(19.4, 30.4), (25.0, 30.4), (24.6, 35.6), (19.8, 35.6)])
        t.poly(_dark(bag, 0.18), [(19.4, 30.4), (25.0, 30.4), (24.8, 32.4), (19.6, 32.4)])
        t.circle(_light(bag, 0.4), 22.2, 32.6, 0.5)
    else:
        t.line(strap, (19.8, 22.8), (15.4, 30.8), 0.9)
        t.ellipse(P.CLOTH["trang_nga"], 15.2, 29.4, 0.9, 1.5)
        t.poly(bag, [(13.6, 30.4), (19.4, 30.4), (19.0, 35.6), (14.0, 35.6)])
        t.poly(_dark(bag, 0.18), [(13.6, 30.4), (19.4, 30.4), (19.2, 32.4), (13.8, 32.4)])
        t.circle(_light(bag, 0.4), 16.4, 32.6, 0.5)


# ---------------------------------------------------------------- heads, hair, beards, headwear


def _brow_color(look):
    if look["hair"] == "bac":
        return (196, 192, 186)
    return P.HAIR[look["hair"]] if look["hair"] != "den" else (40, 32, 30)


def _long_hair_front(t, pal, g):
    cx, cy, r = 17.0, g["cy"], g["r"]
    t.poly(pal["hair"], [(cx - r - 0.4, cy), (cx + r + 0.4, cy), (cx + r + 1.0, cy + 11.5), (cx - r - 1.0, cy + 11.5)])


def _long_hair_back(t, pal, g):
    cx, cy, r = 17.0, g["cy"], g["r"]
    t.poly(pal["hair"], [(cx - r + 0.6, cy), (cx + r - 0.6, cy), (cx + r - 1.6, cy + 13.0), (cx - r + 1.6, cy + 13.0)])


def _long_hair_side(t, pal, g):
    cx, cy, r = 16.0 - g["stoop"], g["cy"], g["r"]
    t.poly(pal["hair"], [(cx + 1.5, cy), (cx + r + 1.0, cy - 0.5), (cx + r + 0.2, cy + 12.5), (cx + 2.8, cy + 12.0)])


def _head_front(t, pal, g, look, back):
    cx, cy, r = 17.0, g["cy"], g["r"]
    skin = pal["skin"]
    t.rect(_dark(skin, 0.1), cx - 1.7, cy + 5.5, 3.4, 3.4)
    for side in (-1, 1):
        t.circle(_dark(skin, 0.16), cx + side * (r - 0.3), cy + 2.0, 1.5)
    if back:
        t.ellipse(pal["hair"], cx, cy - 0.4, r + 0.4, r + 0.2)
        return
    t.ellipse(pal["hair"], cx, cy - 0.8, r + 0.4, r)
    t.ellipse(skin, cx, cy + 1.5, r - 0.5, r - 1.5)
    brow = _brow_color(look)
    for side in (-1, 1):
        t.ellipse(pal["eye"], cx + side * 3.3, cy + 2.0, 0.85, 1.2)
        t.line(brow, (cx + side * 2.2, cy - 0.9), (cx + side * 4.6, cy - 0.7), 0.7)
        t.ellipse(_mix(skin, (226, 120, 108), g["blush"]), cx + side * 4.8, cy + 4.1, 1.3, 0.8)
    if look["gender"] == "female":
        t.ellipse(_mix(skin, (178, 72, 70), 0.55), cx, cy + 5.7, 1.0, 0.5)
    else:
        t.line(_dark(skin, 0.45), (cx - 1.0, cy + 5.6), (cx + 1.0, cy + 5.6), 0.6)


def _head_side(t, pal, g, look):
    cx, cy, r = 16.0 - g["stoop"], g["cy"], g["r"]
    skin = pal["skin"]
    t.rect(_dark(skin, 0.1), cx - 0.6, cy + 5.4, 3.4, 3.6)
    t.ellipse(pal["hair"], cx + 0.8, cy - 0.6, r + 0.3, r + 0.1)
    t.ellipse(skin, cx - 2.3, cy + 1.6, r - 2.9, r - 1.7)   # face on the front half, hair shows at the back
    fx = cx - r + 0.2
    t.circle(skin, fx - 0.1, cy + 2.6, 1.0)
    t.ellipse(_dark(skin, 0.08), cx + 3.1, cy + 2.4, 1.2, 1.6)
    t.circle(_dark(skin, 0.3), cx + 3.1, cy + 2.5, 0.5)
    t.ellipse(pal["eye"], fx + 2.6, cy + 1.8, 0.75, 1.2)
    t.line(_brow_color(look), (fx + 1.7, cy - 0.7), (fx + 3.8, cy - 0.8), 0.7)
    t.ellipse(_mix(skin, (226, 120, 108), g["blush"]), fx + 4.0, cy + 4.0, 1.1, 0.7)
    if look["gender"] == "female":
        t.ellipse(_mix(skin, (178, 72, 70), 0.55), fx + 1.6, cy + 5.5, 0.8, 0.45)
    else:
        t.line(_dark(skin, 0.45), (fx + 0.9, cy + 5.4), (fx + 2.2, cy + 5.4), 0.6)


def _moustache(t, hair, cx, cy, droop):
    for side in (-1, 1):
        t.poly(hair, [(cx + side * 0.3, cy + 4.0), (cx + side * 2.0, cy + 3.9), (cx + side * 3.0, cy + 5.0 + droop),
                      (cx + side * 2.4, cy + 5.3 + droop), (cx + side * 0.3, cy + 4.6)])


def _beard_none(t, pal, g, view):
    return


def _beard_ria(t, pal, g, view):
    cy, hair = g["cy"], pal["hair"]
    if view == "front":
        _moustache(t, hair, 17.0, cy, 0.3)
    else:
        fx = 16.0 - g["stoop"] - g["r"] + 0.2
        t.poly(hair, [(fx + 1.0, cy + 4.0), (fx + 3.2, cy + 4.2), (fx + 2.8, cy + 5.0), (fx + 0.6, cy + 5.1)])


def _beard_chom(t, pal, g, view):
    cy, hair = g["cy"], pal["hair"]
    if view == "front":
        cx = 17.0
        t.poly(hair, [(cx - 1.6, cy + 6.5), (cx + 1.6, cy + 6.5), (cx + 0.9, cy + 9.0), (cx, cy + 10.4),
                      (cx - 0.9, cy + 9.0)])
        _moustache(t, hair, cx, cy, 0.8)
    else:
        fx = 16.0 - g["stoop"] - g["r"] + 0.2
        t.poly(hair, [(fx + 1.4, cy + 6.4), (fx + 4.2, cy + 6.8), (fx + 2.6, cy + 10.2)])
        t.poly(hair, [(fx + 1.0, cy + 4.0), (fx + 3.2, cy + 4.2), (fx + 2.8, cy + 5.2), (fx + 0.6, cy + 5.3)])


def _beard_dai(t, pal, g, view):
    cy, hair = g["cy"], pal["hair"]
    hi = _light(hair, 0.18) if pal["hair"] == P.HAIR["den"] else _dark(hair, 0.12)
    if view == "front":
        cx = 17.0
        t.poly(hair, [(cx - 4.6, cy + 4.6), (cx - 2.6, cy + 6.6), (cx, cy + 7.2), (cx + 2.6, cy + 6.6),
                      (cx + 4.6, cy + 4.6), (cx + 4.0, cy + 9.5), (cx + 2.2, cy + 13.5), (cx, cy + 16.0),
                      (cx - 2.2, cy + 13.5), (cx - 4.0, cy + 9.5)])
        for i in (-1, 0, 1):
            t.line(hi, (cx + i * 1.6, cy + 8.0), (cx + i * 1.0, cy + 13.4), 0.5)
        _moustache(t, hair, cx, cy, 0.8)
    else:
        fx = 16.0 - g["stoop"] - g["r"] + 0.2
        t.poly(hair, [(fx + 0.6, cy + 4.6), (fx + 5.6, cy + 5.4), (fx + 5.0, cy + 9.0), (fx + 3.0, cy + 15.5),
                      (fx + 1.4, cy + 11.0)])
        t.line(hi, (fx + 3.2, cy + 7.0), (fx + 3.0, cy + 13.0), 0.5)


BEARDS = {"none": _beard_none, "ria": _beard_ria, "chom": _beard_chom, "dai": _beard_dai}


def _hw_center(g, view):
    return (17.0 if view == "front" else 16.0 - g["stoop"] + 0.6), g["cy"], g["r"]


def _bun(t, pal, cx, cy, r, view):
    bx = cx if view == "front" else cx + 1.4
    by = cy - r - 1.0
    t.circle(pal["hair"], bx, by, 2.6)
    t.lines(_light(pal["hair"], 0.25), _arc(bx, by, 2.0, 2.0, math.pi * 1.15, math.pi * 1.6, 5), 0.5)
    t.line(PIN, (bx - 3.4, by + 0.8), (bx + 3.4, by - 0.8), 0.5)


def _hw_none(t, pal, g, look, view):
    if look["gender"] != "female":
        cx, cy, r = _hw_center(g, view)
        _bun(t, pal, cx, cy, r, view)


def _hw_bui_toc(t, pal, g, look, view):
    cx, cy, r = _hw_center(g, view)
    _bun(t, pal, cx, cy, r, view)


def _hw_khan_dong(t, pal, g, look, view):
    cx, cy, r = _hw_center(g, view)
    base, hi = P.KHAN_DONG, (70, 74, 92)
    w, low, top = r + 0.9, cy - 3.2, cy - r - 1.4
    bottom = [(cx + w * math.cos(math.pi * i / 10.0), low + 1.0 * math.sin(math.pi * i / 10.0)) for i in range(11)]
    t.poly(base, [(cx - w, low), (cx - w + 0.5, top), (cx + w - 0.5, top), (cx + w, low)] + bottom)
    t.ellipse(_light(base, 0.12), cx, top, w - 0.5, 1.4)
    for y in (cy - 5.6, cy - 8.0):
        t.lines(hi, [(cx + (w - 0.2) * math.cos(a), y + 0.9 * math.sin(a))
                     for a in [math.pi * (0.08 + 0.84 * j / 8.0) for j in range(9)]], 0.6)
    t.line(hi, (cx - 5.4, low + 0.3), (cx + 1.0, top + 0.6), 0.6)
    t.line(hi, (cx + 5.4, low + 0.3), (cx - 1.0, top + 0.6), 0.6)


def _hw_khan_van(t, pal, g, look, view):
    cx, cy, r = _hw_center(g, view)
    base = P.KHAN_VAN if look["age"] != "old" else P.KHAN_VAN_OLD
    hi = _light(base, 0.2)
    top = _arc(cx, cy - 2.6, r + 1.3, r - 0.2, math.pi, 2 * math.pi, 16)
    edge = [(cx + r + 1.3, cy - 2.6), (cx + r - 0.6, cy - 4.2), (cx + 3.6, cy - 6.2), (cx, cy - 4.6),
            (cx - 3.6, cy - 6.2), (cx - r + 0.6, cy - 4.2), (cx - r - 1.3, cy - 2.6)]
    t.poly(base, top + edge)
    t.lines(hi, _arc(cx, cy - 4.6, r + 0.2, r - 2.8, math.pi * 1.1, math.pi * 1.9, 10), 0.6)
    t.line(hi, (cx, cy - 5.2), (cx - 4.4, cy - r - 1.2), 0.6)
    t.line(hi, (cx, cy - 5.2), (cx + 4.4, cy - r - 1.2), 0.6)


def _hw_khan_quan(t, pal, g, look, view):
    cx, cy, r = _hw_center(g, view)
    base = pal["head_cloth"]
    hi, lo = _light(base, 0.18), _dark(base, 0.25)
    w = r + 1.0
    top = _arc(cx, cy - 3.0, w, r - 1.2, math.pi, 2 * math.pi, 16)
    bottom = [(cx + w * math.cos(math.pi * i / 12.0), cy - 3.2 - 2.2 * math.sin(math.pi * i / 12.0))
              for i in range(13)]
    t.poly(base, top + bottom)
    for off in (1.8, 3.6):
        t.lines(hi, [(cx + (w - 0.6) * math.cos(a), cy - 3.2 - off - (2.2 - off * 0.2) * math.sin(a))
                     for a in [math.pi * (0.1 + 0.8 * j / 8.0) for j in range(9)]], 0.5)
    kx, ky = cx + r + 0.4, cy - 4.6
    t.poly(lo, [(kx - 0.4, ky + 0.4), (kx + 1.9, ky + 5.6), (kx + 0.6, ky + 6.0), (kx - 0.9, ky + 1.1)])
    t.poly(lo, [(kx, ky), (kx + 3.0, ky + 4.0), (kx + 2.0, ky + 4.8), (kx - 0.6, ky + 1.1)])
    t.circle(base, kx, ky, 1.6)
    t.circle(hi, kx - 0.4, ky - 0.4, 0.5)


def _hw_non_la(t, pal, g, look, view):
    cx, cy, r = _hw_center(g, view)
    straw = pal["straw"]
    apex, by, wd = (cx, 0.9), cy - 4.6, 12.6
    brim = [(cx + wd * math.cos(math.pi * i / 12.0), by + 2.0 * math.sin(math.pi * i / 12.0)) for i in range(13)]
    t.poly(straw, [apex] + brim)
    t.poly(_dark(straw, 0.12), [apex] + brim[6:])
    for i in range(2, 12, 2):
        t.line(_dark(straw, 0.24), apex, brim[i], 0.5)
    t.lines(_dark(straw, 0.38), brim, 0.8)


def _hw_non_chop(t, pal, g, look, view):
    cx, cy, r = _hw_center(g, view)
    base = P.NON_CHOP
    apex, by, wd = (cx, 1.4), cy - 5.0, r + 1.8
    brim = [(cx + wd * math.cos(math.pi * i / 10.0), by + 1.5 * math.sin(math.pi * i / 10.0)) for i in range(11)]
    t.poly(base, [apex] + brim)
    t.poly(_light(base, 0.14), [apex] + brim[:5])
    t.lines((150, 52, 42), _arc(cx, by - 1.3, wd - 2.6, 1.0, 0.08 * math.pi, 0.92 * math.pi, 8), 0.9)
    t.lines(_dark(base, 0.4), brim, 0.7)
    for a in (-0.5, 0.0, 0.5):
        t.line(P.NON_CHOP_RED, (apex[0], apex[1] + 0.6), (apex[0] + 2.4 * math.sin(a), apex[1] + 3.4), 0.5)
    t.circle(P.NON_CHOP_RED, apex[0], apex[1] + 0.4, 1.2)


HEADWEAR = {
    "none": _hw_none, "khan_dong": _hw_khan_dong, "khan_van": _hw_khan_van, "khan_quan": _hw_khan_quan,
    "non_la": _hw_non_la, "non_chop": _hw_non_chop, "bui_toc": _hw_bui_toc,
}


# ---------------------------------------------------------------- accessories

LONG = ("gay", "giao", "co", "mai_cheo")
SMALL = ("riu", "bo_lua", "gio", "am_tra", "sach", "but_long", "tu_va")
HOLD = LONG + SMALL


def _anchor(view, kind):
    """(hand x, hand y, forward sign) of the hand holding `kind`."""
    if view == "front":
        return HAND_FRONT[0], HAND_FRONT[1], 1
    if kind in LONG:
        return HAND_SIDE_BACK[0], HAND_SIDE_BACK[1], 1
    return HAND_SIDE[0], HAND_SIDE[1], -1


def _acc_gay(t, pal, view):
    hx, hy, fw = _anchor(view, "gay")
    wood = pal["wood"]
    t.line(_dark(wood, 0.1), (hx + 0.3 * fw, hy - 11.0), (hx + 0.9 * fw, 42.6), 1.3)
    t.circle(_dark(wood, 0.25), hx + 0.3 * fw, hy - 11.2, 1.0)
    t.circle(pal["skin"], hx + 0.4 * fw, hy - 0.2, 1.45)


def _acc_giao(t, pal, view):
    hx, hy, fw = _anchor(view, "giao")
    t.line(pal["wood"], (hx, 6.0), (hx, 42.6), 1.1)
    t.poly(pal["steel"], [(hx, 1.4), (hx + 1.4, 4.2), (hx, 6.6), (hx - 1.4, 4.2)])
    t.line(_dark(pal["steel"], 0.3), (hx, 2.0), (hx, 6.0), 0.5)
    t.poly(TASSEL, [(hx - 1.2, 6.6), (hx + 1.2, 6.6), (hx + 1.8, 9.0), (hx, 8.2), (hx - 1.8, 9.0)])
    t.circle(pal["skin"], hx, hy - 0.2, 1.45)


def _acc_co(t, pal, view):
    hx, hy, fw = _anchor(view, "co")
    t.line(pal["wood"], (hx, 1.8), (hx, 42.6), 1.0)
    x0, x1 = hx + 0.5 * fw, hx + 5.8 * fw
    t.poly(P.FLAG, [(x0, 2.2), (x1, 2.8), (x1 - 0.3 * fw, 9.2), (x0, 8.8)])
    t.line(P.FLAG_GOLD, (x0, 2.2), (x1, 2.8), 0.6)
    t.circle(P.FLAG_GOLD, hx + 3.2 * fw, 5.7, 1.1, 0.5)
    t.circle(P.FLAG_GOLD, hx, 1.8, 0.8)
    t.circle(pal["skin"], hx, hy - 0.2, 1.45)


def _acc_mai_cheo(t, pal, view):
    hx, hy, fw = _anchor(view, "mai_cheo")
    wood = pal["wood"]
    t.line(wood, (hx + 2.0 * fw, 11.0), (hx - 1.2 * fw, 42.6), 1.1)
    t.poly(_light(wood, 0.1), [(hx + 1.2 * fw, 1.6), (hx + 3.4 * fw, 2.4), (hx + 3.0 * fw, 10.4),
                               (hx + 2.0 * fw, 12.2), (hx + 0.9 * fw, 10.2)])
    t.line(_dark(wood, 0.25), (hx + 2.2 * fw, 2.8), (hx + 2.0 * fw, 10.4), 0.5)
    t.circle(pal["skin"], hx + 0.1 * fw, hy - 0.2, 1.45)


def _acc_riu(t, pal, view):
    hx, hy, fw = _anchor(view, "riu")
    if view == "front":
        a, b = (hx - 0.4, hy + 1.0), (hx + 2.6, hy - 14.6)
        head = [(b[0] - 1.0, b[1] - 1.4), (b[0] + 3.0, b[1] - 2.6), (b[0] + 3.4, b[1] + 2.2), (b[0] + 0.4, b[1] + 2.4)]
    else:
        a, b = (hx, hy + 1.0), (hx + 9.2, hy - 13.4)
        head = [(b[0] - 0.6, b[1] - 1.8), (b[0] + 3.4, b[1] - 2.0), (b[0] + 3.0, b[1] + 2.6), (b[0] + 0.2, b[1] + 1.8)]
    t.line(pal["wood"], a, b, 1.1)
    t.poly(pal["steel"], head)
    t.line(_dark(pal["steel"], 0.35), head[1], head[2], 0.6)
    t.circle(pal["skin"], hx, hy - 0.2, 1.45)


def _acc_bo_lua(t, pal, view):
    hx, hy, fw = _anchor(view, "bo_lua")
    stem = (176, 160, 72)
    for i in range(5):
        tip = (hx + (-2.6 + 1.3 * i), hy - 8.2 - (0.8 if 0 < i < 4 else 0.0))
        t.line(stem, (hx, hy + 1.8), tip, 0.5)
        t.ellipse(P.GOLD, tip[0], tip[1], 0.8, 1.5)
        t.ellipse(_dark(P.GOLD, 0.1), tip[0] + 0.2 * fw, tip[1] + 1.8, 0.6, 1.0)
    t.line((150, 110, 62), (hx - 1.1, hy + 0.2), (hx + 1.1, hy + 0.2), 0.8)
    t.circle(pal["skin"], hx, hy + 0.6, 1.45)


def _acc_gio(t, pal, view):
    hx, hy, fw = _anchor(view, "gio")
    cx, cy = hx + 0.6 * fw, hy + 3.0
    dark = _dark(P.BASKET, 0.25)
    t.lines(dark, _arc(cx, cy - 2.0, 2.4, 2.6, math.pi, 2 * math.pi, 8), 0.6)
    t.ellipse(dark, cx, cy, 3.3, 2.7)
    t.ellipse(P.BASKET, cx, cy, 3.0, 2.4)
    for i in (-1, 0, 1):
        t.line(dark, (cx + i * 1.4, cy - 1.6), (cx + i * 1.2, cy + 2.0), 0.5)
    t.ellipse(dark, cx, cy - 2.0, 3.0, 0.7, 0.5)
    t.circle(pal["skin"], hx, hy - 0.4, 1.45)


def _acc_am_tra(t, pal, view):
    hx, hy, fw = _anchor(view, "am_tra")
    cx, cy = hx + 0.9 * fw, hy + 2.4
    clay = P.CLAY
    t.poly(_dark(clay, 0.1), [(cx + 2.0 * fw, cy), (cx + 4.2 * fw, cy - 2.2), (cx + 4.6 * fw, cy - 1.8),
                              (cx + 2.4 * fw, cy + 1.0)])
    t.ellipse(_dark(clay, 0.2), cx, cy, 2.7, 2.2)
    t.ellipse(clay, cx, cy, 2.5, 2.0)
    t.ellipse(_light(clay, 0.2), cx, cy - 1.8, 1.4, 0.5)
    t.circle(_dark(clay, 0.3), cx, cy - 2.3, 0.5)
    t.circle(pal["skin"], hx - 0.6 * fw, hy + 0.6, 1.45)


def _acc_sach(t, pal, view):
    if view == "front":
        pts, hand = [(19.4, 24.6), (25.6, 23.8), (26.2, 29.2), (20.0, 30.0)], (26.2, 29.6)
    else:
        pts, hand = [(9.6, 24.4), (15.4, 24.0), (15.6, 29.2), (9.8, 29.6)], (12.8, 30.0)
    page = (238, 228, 204)
    t.poly(_dark(P.BOOK, 0.2), [(x + 0.4, y + 0.6) for x, y in pts])
    t.poly(P.BOOK, pts)
    inner = [(pts[0][0] + 1.0, pts[0][1] + 0.9), (pts[1][0] - 0.8, pts[1][1] + 0.8), (pts[2][0] - 0.8, pts[2][1] - 0.8),
             (pts[3][0] + 1.0, pts[3][1] - 0.9)]
    t.poly(page, inner)
    for i in range(2):
        y0 = inner[0][1] + 1.4 + i * 1.6
        t.line(_dark(page, 0.35), (inner[0][0] + 0.8, y0), (inner[1][0] - 0.8, y0 - 0.6), 0.5)
    t.circle(pal["skin"], hand[0], hand[1], 1.45)


def _acc_but_long(t, pal, view):
    hx, hy, fw = _anchor(view, "but_long")
    t.line(P.BRUSH, (hx - 0.2 * fw, hy + 2.4), (hx + 1.4 * fw, hy - 7.6), 0.9)
    t.poly((40, 36, 36), [(hx + 1.0 * fw, hy - 7.2), (hx + 1.9 * fw, hy - 7.0), (hx + 1.8 * fw, hy - 9.8)])
    t.line((176, 52, 44), (hx - 0.1 * fw, hy + 1.6), (hx + 0.1 * fw, hy + 0.6), 0.9)
    t.circle(pal["skin"], hx, hy - 0.2, 1.45)


def _acc_tu_va(t, pal, view):
    hx, hy, fw = _anchor(view, "tu_va")
    n = 8
    outer, inner = [], []
    for i in range(n + 1):
        s = i / float(n)
        x = hx + (-1.0 + 4.6 * s) * fw
        y = hy + 2.8 - 10.4 * s - 1.6 * math.sin(math.pi * s)
        r = 1.8 * (1 - s) + 0.45
        outer.append((x - r * 0.8 * fw, y - r * 0.6))
        inner.append((x + r * 0.8 * fw, y + r * 0.6))
    shape = outer + inner[::-1]
    t.poly(_dark(P.IVORY, 0.18), [(x + 0.3 * fw, y + 0.5) for x, y in shape])
    t.poly(P.IVORY, shape)
    t.poly((72, 52, 40), outer[-2:] + inner[-2:][::-1])
    for j in (3, 5):
        t.line((150, 62, 46), outer[j], inner[j], 0.6)
    t.ellipse((60, 44, 34), hx - 1.0 * fw, hy + 2.8, 1.2, 1.4)
    t.circle(pal["skin"], hx + 0.6 * fw, hy - 1.2, 1.45)


def _acc_kiem(t, pal, view):
    if view == "front":
        tip, top = (7.4, 36.4), (25.0, 18.6)
    else:
        tip, top = (27.4, 37.2), (13.6, 29.6)
    dx, dy = top[0] - tip[0], top[1] - tip[1]
    n = math.hypot(dx, dy)
    d = (dx / n, dy / n)
    perp = (-d[1], d[0])
    t.line(SCABBARD, tip, top, 1.6)
    t.line(P.HILT, (top[0] - perp[0] * 1.6, top[1] - perp[1] * 1.6), (top[0] + perp[0] * 1.6, top[1] + perp[1] * 1.6),
           0.9)
    end = (top[0] + d[0] * 2.6, top[1] + d[1] * 2.6)
    t.line(P.HILT, top, end, 1.0)
    t.circle(P.HILT, end[0] + d[0] * 0.4, end[1] + d[1] * 0.4, 0.8)


def _acc_cung(t, pal, view):
    bow = _dark(pal["wood"], 0.2)
    string = (226, 220, 200)
    if view == "front":
        pts = [(6.6 - 4.2 * math.sin(math.pi * i / 12.0), 12.0 + 25.0 * i / 12.0) for i in range(13)]
        t.lines(bow, pts, 1.3)
        t.line(string, pts[0], pts[-1], 0.5)
        for x0, x1 in ((25.6, 27.4), (26.6, 28.8)):
            t.line(pal["wood"], (x0, 22.0), (x1, 15.6), 0.6)
            t.poly((214, 206, 190), [(x1, 15.6), (x1 - 1.0, 17.6), (x1 + 0.6, 17.8)])
    else:
        pts = [(24.0 + 4.0 * math.sin(math.pi * i / 12.0), 12.5 + 24.0 * i / 12.0) for i in range(13)]
        t.lines(bow, pts, 1.3)
        t.line(string, pts[0], pts[-1], 0.5)


def _acc_luoi(t, pal, view):
    rope = P.ROPE
    dark = _dark(rope, 0.3)
    if view == "front":
        quad = [(2.6, 19.6), (10.6, 18.4), (11.4, 30.8), (3.6, 32.6)]
    else:
        quad = [(20.4, 19.2), (28.2, 19.8), (28.6, 32.4), (21.0, 32.0)]
    t.poly(_dark(rope, 0.15), [(x + 0.3, y + 0.5) for x, y in quad])
    t.poly(rope, quad)
    a, b, c, d = quad

    def lerp(p, q, s):
        return (p[0] + (q[0] - p[0]) * s, p[1] + (q[1] - p[1]) * s)

    for i in range(1, 5):
        s = i / 5.0
        t.line(dark, lerp(a, d, s), lerp(b, c, s), 0.45)
        t.line(dark, lerp(a, b, s), lerp(d, c, s), 0.45)
    for i in range(3):
        p = lerp(a, b, 0.17 + 0.33 * i)
        t.circle(P.FLOAT, p[0], p[1] + 0.4, 0.95)


def _acc_bo_cui(t, pal, view):
    wood = pal["wood"]
    if view == "front":
        logs = (((4.2, 17.8), (29.8, 14.4)), ((2.6, 20.6), (31.4, 17.0)), ((3.2, 23.6), (30.8, 20.0)))
    else:
        logs = (((21.0, 35.4), (25.4, 12.6)), ((23.2, 35.8), (28.2, 13.4)), ((25.2, 35.0), (30.4, 14.6)))
    for i, (a, b) in enumerate(logs):
        col = _mix(wood, (96, 70, 46), i / 3.0)
        t.line(_dark(col, 0.25), a, b, 2.6)
        t.line(col, a, b, 2.0)
        for p in ((a, b) if view == "front" else (b,)):
            t.circle(LOG_END, p[0], p[1], 1.1)
            t.circle(_dark(LOG_END, 0.3), p[0], p[1], 1.1, 0.4)
    tie = (70, 50, 36)
    if view == "front":
        for x in (8.6, 25.4):
            t.line(tie, (x, 15.0 + (25.4 - x) * 0.05), (x + 0.4, 23.6), 0.6)
    else:
        t.line(tie, (21.6, 28.0), (28.6, 28.6), 0.6)


# name -> (drawer, layer per direction): "under" = behind the body, "mid" = over the arms (front view only),
# "over" = in front of everything; a missing direction is not drawn (the book is hidden in the back view).
_HAND = {"down": "over", "up": "under", "left": "over"}
_POLE = {"down": "over", "up": "under", "left": "under"}
ACCESSORIES = {
    "none": (None, {}),
    "gay": (_acc_gay, _POLE),
    "giao": (_acc_giao, _POLE),
    "kiem": (_acc_kiem, {"down": "under", "up": "over", "left": "over"}),
    "cung": (_acc_cung, {"down": "under", "up": "over", "left": "under"}),
    "co": (_acc_co, _POLE),
    "luoi": (_acc_luoi, {"down": "mid", "up": "over", "left": "under"}),
    "mai_cheo": (_acc_mai_cheo, _POLE),
    "riu": (_acc_riu, _HAND),
    "bo_cui": (_acc_bo_cui, {"down": "under", "up": "over", "left": "under"}),
    "bo_lua": (_acc_bo_lua, _HAND),
    "gio": (_acc_gio, _HAND),
    "am_tra": (_acc_am_tra, _HAND),
    "sach": (_acc_sach, {"down": "over", "left": "over"}),
    "but_long": (_acc_but_long, _HAND),
    "tu_va": (_acc_tu_va, _HAND),
}

# Every CHOICES key -> the table that draws (or colours) each of its values (tests: same value sets).
DRAWERS = {
    "age": AGE, "gender": GENDER, "hair": P.HAIR, "beard": BEARDS, "headwear": HEADWEAR, "outfit": OUTFITS,
    "outfit_color": P.CLOTH, "accessory": ACCESSORIES,
}


# ---------------------------------------------------------------- figure


def _draw_front(pen, look, extras, pal, g, back):
    """"down" (back=False) or "up" (back=True: the same layout mirrored, no face, back items on top)."""
    t = _T(pen, mirror=back)
    up = t.shift(0, g["bob"])
    acc, (fn, layers) = look["accessory"], ACCESSORIES[look["accessory"]]
    layer = layers.get("up" if back else "down")
    hold = acc in HOLD and not (back and layer is None)
    if fn and layer == "under":
        fn(up, pal, "front")
    if _long_hair(look) and not back:
        _long_hair_front(up, pal, g)
    _legs_front(t, pal, g, look)
    _torso(up, pal, g, look, "front")
    if _long_hair(look) and back:
        _long_hair_back(up, pal, g)
    if extras.get("satchel"):
        _satchel(up, pal, "front")
    _arms_front(up, pal, g, look, hold)
    if fn and layer == "mid":
        fn(up, pal, "front")
    _head_front(up, pal, g, look, back)
    if not back:
        BEARDS[look["beard"]](up, pal, g, "front")
    HEADWEAR[look["headwear"]](up, pal, g, look, "front")
    if fn and layer == "over":
        fn(up, pal, "front")


def _draw_side(pen, look, extras, pal, g):
    """"left" (profile facing left); "right" is this frame mirrored."""
    t = _T(pen)
    up = t.shift(0, g["bob"])
    acc, (fn, layers) = look["accessory"], ACCESSORIES[look["accessory"]]
    layer = layers.get("left")
    step = g["step"]
    off = (-3.0, 0.0, 3.0, 0.0)[step] if step is not None else 0.0
    if fn and layer == "under":
        fn(up, pal, "side")
    far_hand = HAND_SIDE_BACK if acc in LONG else (18.2 + off * 0.8, 30.2)
    _arm(up, pal, look, (18.2, 23.4), far_hand, _dark(pal["cloth_dark"], 0.2))
    _legs_side(t, pal, g, look)
    _torso(up, pal, g, look, "side")
    if _long_hair(look):
        _long_hair_side(up, pal, g)
    if extras.get("satchel"):
        _satchel(up, pal, "side")
    near_hand = HAND_SIDE if acc in SMALL else (16.8 - off * 0.8, 30.4)
    _arm(up, pal, look, (16.8, 23.6), near_hand)
    _head_side(up, pal, g, look)
    BEARDS[look["beard"]](up, pal, g, "side")
    HEADWEAR[look["headwear"]](up, pal, g, look, "side")
    if fn and layer == "over":
        fn(up, pal, "side")


def _size(scale):
    return max(1, int(round(FRAME_W * scale))), max(1, int(round(FRAME_H * scale)))


def _render(key, direction, pose, index, scale):
    look, extras = dict(key[0]), dict(key[2])
    pal = palette(key)
    w, h = _size(scale)
    bw, bh = w * SUPERSAMPLE, h * SUPERSAMPLE
    big = pygame.Surface((bw, bh), pygame.SRCALPHA)
    big.fill((0, 0, 0, 0))
    k = bw / float(FRAME_W)
    pen = _Pen(big, k)
    g = _geom(look, pose, index)
    if direction == "left":
        _draw_side(pen, look, extras, pal, g)
    else:
        _draw_front(pen, look, extras, pal, g, back=(direction == "up"))
    edge = pygame.mask.from_surface(big).to_surface(setcolor=OUTLINE + (255,), unsetcolor=(0, 0, 0, 0))
    out = pygame.Surface((bw, bh), pygame.SRCALPHA)
    out.fill((0, 0, 0, 0))
    o = max(1, int(round(0.9 * k)))
    for dx, dy in ((-o, 0), (o, 0), (0, -o), (0, o)):
        out.blit(edge, (dx, dy))
    out.blit(big, (0, 0))
    try:
        return pygame.transform.smoothscale(out, (w, h))
    except (ValueError, pygame.error):
        return pygame.transform.scale(out, (w, h))


def _fallback(scale):
    w, h = _size(scale)
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    s.fill((0, 0, 0, 0))
    body = pygame.Rect(0, 0, max(2, int(16 * scale)), max(2, int(20 * scale)))
    body.midbottom = (w // 2, int(FEET[1] * scale))
    pygame.draw.rect(s, (122, 84, 56), body, border_radius=max(1, int(6 * scale)))
    pygame.draw.rect(s, OUTLINE, body, 1, border_radius=max(1, int(6 * scale)))
    head = (w // 2, body.top - int(7 * scale))
    pygame.draw.circle(s, P.SKIN[1], head, max(2, int(8 * scale)))
    pygame.draw.circle(s, OUTLINE, head, max(2, int(8 * scale)), 1)
    return s


def _finish(surf):
    if pygame.display.get_init() and pygame.display.get_surface() is not None:
        try:
            return surf.convert_alpha()
        except pygame.error:
            return surf
    return surf


def _store(ck, surf):
    if len(_CACHE) >= _CACHE_MAX:
        _CACHE.clear()
    _CACHE[ck] = surf
    return surf


def frame(key, direction, pose, index, scale=1.0):
    """Cached frame Surface (SRCALPHA, FRAME_W x FRAME_H * scale, feet at FEET * scale). Never raises."""
    global last_error
    scale = round(float(scale), 3)
    ck = (key, direction, pose, int(index), scale)
    surf = _CACHE.get(ck)
    if surf is not None:
        return surf
    try:
        if direction not in DIRECTIONS or pose not in POSES:
            raise ValueError("bad sprite frame %r %r" % (direction, pose))
        if direction == "right":
            surf = pygame.transform.flip(frame(key, "left", pose, index, scale), True, False)
        else:
            surf = _finish(_render(key, direction, pose, int(index), scale))
    except Exception as exc:  # never crash the map: a plain figure instead
        last_error = exc
        surf = _finish(_fallback(scale))
    return _store(ck, surf)


def silhouette(key, scale=1.0):
    """Cached grey, faceless figure of `key` (standing, facing down) for locked locations."""
    global last_error
    scale = round(float(scale), 3)
    ck = (key, "silhouette", scale)
    surf = _CACHE.get(ck)
    if surf is not None:
        return surf
    base = frame(key, "down", "idle", 0, scale)
    try:
        mask = pygame.mask.from_surface(base, 1)
        surf = mask.to_surface(setcolor=SILHOUETTE, unsetcolor=(0, 0, 0, 0))
        for p in mask.outline():   # a light rim keeps the dark figure readable on dark map areas
            surf.set_at(p, SILHOUETTE_EDGE)
        surf = _finish(surf)
    except Exception as exc:
        last_error = exc
        surf = base
    return _store(ck, surf)


def shadow(scale=1.0):
    """Cached soft ellipse drawn under a character's feet."""
    scale = round(float(scale), 3)
    ck = ("shadow", scale)
    surf = _CACHE.get(ck)
    if surf is not None:
        return surf
    s = pygame.Surface((max(2, int(round(22 * scale))), max(2, int(round(8 * scale)))), pygame.SRCALPHA)
    s.fill((0, 0, 0, 0))
    pygame.draw.ellipse(s, SHADOW, s.get_rect())
    return _store(ck, _finish(s))


def clear_cache():
    _CACHE.clear()
