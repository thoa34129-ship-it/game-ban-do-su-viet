"""Procedural portraits of the fictional NPCs of the quest dialogue (original flat-vector art).

Nothing is loaded from disk: every portrait is drawn at runtime with pygame.draw, so there is no image file
and no third-party copyright. The look comes from the optional `npc.appearance` of the chapter files
(docs/DATA_SCHEMA.md, npcAppearance); a missing or invalid key is derived from the NPC name and title
("Cụ/Ông/Bà" -> old, "Chị/Cô/Bà" -> female, "Thầy đồ/nho" -> scholar, "chài" -> fisherman, "lái/đò" ->
boatman, "binh/lính" -> soldier, ...). Small variations (skin tone, face proportions, background tint)
are seeded by the NPC name, so the same NPC always looks the same.

A portrait is drawn once at 2x and smooth-scaled down (cheap anti-aliasing), then cached per NPC and size.
portrait() never raises: on any failure it returns None and the caller draws the initials placeholder.
"""

import math
import random
import unicodedata

import pygame

# Same values as backend/app/content/limits.py NPC_APPEARANCE (checked by tests/test_npc_portrait.py).
CHOICES = {
    "age": ("young", "adult", "old"),
    "gender": ("male", "female"),
    "headwear": ("none", "khan_dong", "khan_van", "khan_quan", "non_la", "non_chop", "bui_toc"),
    "hair": ("den", "muoi_tieu", "bac"),
    "beard": ("none", "ria", "chom", "dai"),
    "outfit": ("ao_nau", "ao_ngan", "ao_dai", "ao_giap", "ao_tu_than"),
    "outfit_color": ("nau", "cham", "den", "xanh_reu", "do_tram", "vang_dat", "trang_nga"),
    "accessory": (
        "none", "gay", "giao", "kiem", "cung", "co", "luoi", "mai_cheo", "riu", "bo_cui", "bo_lua", "gio",
        "am_tra", "sach", "but_long", "tu_va",
    ),
}

DESIGN = (228, 288)   # design space of every coordinate below (the quest panel art size)
SUPERSAMPLE = 2
RADIUS = 8            # rounded corners of the portrait

SKIN = ((238, 200, 162), (230, 187, 148), (219, 172, 132), (207, 158, 118), (194, 145, 106))
HAIR = {"den": (36, 31, 30), "muoi_tieu": (128, 123, 118), "bac": (222, 218, 210)}
CLOTH = {
    "nau": (122, 84, 56), "cham": (50, 68, 112), "den": (46, 46, 54), "xanh_reu": (80, 106, 72),
    "do_tram": (138, 52, 46), "vang_dat": (178, 134, 66), "trang_nga": (226, 214, 190),
}
HEAD_CLOTH = {
    "nau": (92, 62, 42), "cham": (38, 52, 90), "den": (36, 36, 42), "xanh_reu": (58, 80, 54),
    "do_tram": (152, 50, 44), "vang_dat": (58, 70, 108), "trang_nga": (68, 54, 46),
}
WOOD = (132, 92, 58)
STEEL = (196, 202, 210)
STRAW = (220, 192, 134)
# Named colours of the headwear, outfits and accessories (shared with the map sprites, ui/sprites.py).
KHAN_DONG = (32, 34, 44)
KHAN_VAN = (52, 40, 36)
KHAN_VAN_OLD = (78, 56, 42)
NON_CHOP = (72, 52, 38)
NON_CHOP_RED = (176, 52, 44)
YEM = (206, 98, 72)
YEM_OLD = (234, 222, 196)
AO_DAI_INNER = (234, 228, 212)
LEATHER = (104, 70, 44)
ROPE = (210, 192, 150)
FLOAT = (214, 96, 60)
GOLD = (226, 186, 84)
CLAY = (122, 70, 46)
IVORY = (222, 204, 166)
BOOK = (122, 46, 40)
BASKET = (176, 138, 82)
FLAG = (176, 46, 40)
FLAG_GOLD = (228, 186, 88)
BRUSH = (196, 170, 112)
HILT = (196, 168, 92)

# Background scene (sky -> ground gradient + a faint silhouette) chosen from the accessory.
SCENES = {
    "water": ((52, 86, 118), (118, 150, 166)),
    "forest": ((52, 84, 74), (118, 142, 108)),
    "field": ((92, 116, 104), (190, 176, 118)),
    "town": ((92, 72, 66), (176, 140, 106)),
    "camp": ((78, 62, 80), (168, 118, 96)),
    "village": ((58, 82, 108), (128, 140, 136)),
}
SCENE_OF = {
    "luoi": "water", "mai_cheo": "water", "riu": "forest", "bo_cui": "forest", "cung": "forest",
    "tu_va": "forest", "bo_lua": "field", "gio": "field", "am_tra": "town", "sach": "town",
    "but_long": "town", "gay": "town", "giao": "camp", "co": "camp", "kiem": "camp",
}

# (role, keywords, look). Single words match whole words; phrases match as substrings. First match wins.
ROLES = (
    ("scholar", ("thầy", "đồ", "nho", "dạy chữ", "nghè"),
     {"headwear": "khan_dong", "outfit": "ao_dai", "outfit_color": "cham", "accessory": "but_long"}),
    ("fisher", ("chài", "ngư dân", "lưới"),
     {"headwear": "non_la", "outfit": "ao_nau", "outfit_color": "nau", "accessory": "luoi"}),
    ("boatman", ("lái đò", "đò", "chèo", "thủy binh", "lái", "thuyền"),
     {"headwear": "non_la", "outfit": "ao_nau", "outfit_color": "nau", "accessory": "mai_cheo"}),
    ("hunter", ("săn",),
     {"headwear": "khan_quan", "outfit": "ao_ngan", "outfit_color": "cham", "accessory": "cung"}),
    ("woodcutter", ("củi", "tiều", "đốn", "gỗ", "rừng"),
     {"headwear": "khan_quan", "outfit": "ao_ngan", "outfit_color": "nau", "accessory": "riu"}),
    ("farmer", ("nông", "lúa", "ruộng", "cấy"),
     {"headwear": "non_la", "outfit": "ao_nau", "outfit_color": "vang_dat", "accessory": "bo_lua"}),
    ("vendor", ("hàng nước", "bán", "chợ", "buôn"),
     {"headwear": "khan_quan", "outfit": "ao_nau", "outfit_color": "nau", "accessory": "am_tra"}),
    ("elder", ("trưởng", "trùm", "già làng"),
     {"headwear": "khan_quan", "outfit": "ao_nau", "outfit_color": "den", "accessory": "tu_va"}),
    ("soldier", ("binh", "lính", "trinh sát", "quân"),
     {"headwear": "non_chop", "outfit": "ao_giap", "outfit_color": "nau", "accessory": "giao"}),
    ("guard", ("giữ cổng", "canh"),
     {"headwear": "khan_quan", "outfit": "ao_nau", "outfit_color": "cham", "accessory": "gay"}),
)
VILLAGER = {"headwear": "khan_quan", "outfit": "ao_nau", "outfit_color": "nau", "accessory": "none"}
FEMALE_WORDS = ("chị", "cô", "bà", "mẹ", "thím", "mợ", "o")
OLD_WORDS = ("cụ", "ông", "bà", "lão")
YOUNG_WORDS = ("anh", "chị", "cô", "em", "cậu")

_CACHE = {}
_CACHE_MAX = 64
last_error = None     # the last render failure (for debugging and tests)


# ---------------------------------------------------------------- appearance


def _norm(value):
    return unicodedata.normalize("NFC", str(value or "")).lower()


def _matches(keyword, words, joined):
    return (" " + keyword + " ") in joined if " " in keyword else keyword in words


def derive(name, title):
    """A complete appearance derived from the name and title keywords only."""
    n, t = _norm(name), _norm(title)
    first = n.split()[0] if n.split() else ""
    words = set((n + " " + t).replace(",", " ").split())
    joined = " " + " ".join((n + " " + t).split()) + " "
    female = first in FEMALE_WORDS or " nữ " in joined or "phụ nữ" in joined
    age = "old" if first in OLD_WORDS or "lão" in words or "già" in words else (
        "young" if first in YOUNG_WORDS else "adult")
    role, look = "villager", dict(VILLAGER)
    for rname, keywords, preset in ROLES:
        if any(_matches(k, words, joined) for k in keywords):
            role, look = rname, dict(preset)
            break
    if female:
        if look["headwear"] in ("khan_dong", "khan_quan") and role not in ("soldier", "hunter"):
            look["headwear"] = "khan_van"
        if look["outfit"] in ("ao_nau", "ao_dai"):
            look["outfit"] = "ao_tu_than"
    if role == "scholar" and age == "old":
        look["accessory"] = "sach"
    look["age"] = age
    look["gender"] = "female" if female else "male"
    look["hair"] = ("bac" if first == "cụ" else "muoi_tieu") if age == "old" else "den"
    if female or age == "young":
        look["beard"] = "none"
    elif age == "old":
        look["beard"] = "dai" if role == "scholar" or first == "cụ" else "chom"
    else:
        look["beard"] = "ria"
    return look


def resolve(name, title, appearance=None):
    """derive(name, title) overridden by every valid (key, value) of `appearance` (dict or pairs)."""
    look = derive(name, title)
    given = dict(appearance or ())
    for key, value in given.items():
        if key in CHOICES and value in CHOICES[key]:
            look[key] = value
    if look["gender"] == "female":
        look["beard"] = "none"
    return look


def look_and_skin(name, title, appearance=None):
    """(resolved look, skin colour) of an NPC: the same skin tone the portrait picks (seeded by the name)."""
    look = resolve(name, title, appearance)
    skin = _geometry(look, random.Random("npc:" + _norm(name)))["skin"]
    return look, skin


# ---------------------------------------------------------------- drawing helpers


def _mix(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def _dark(c, t):
    return _mix(c, (18, 14, 12), t)


def _light(c, t):
    return _mix(c, (255, 250, 238), t)


def _arc(cx, cy, rx, ry, a0, a1, n=24):
    return [(cx + rx * math.cos(a0 + (a1 - a0) * i / n), cy + ry * math.sin(a0 + (a1 - a0) * i / n))
            for i in range(n + 1)]


class _Pen:
    """pygame.draw in design coordinates (scaled by k)."""

    def __init__(self, surf, k):
        self.surf, self.k = surf, k

    def _p(self, pt):
        return (pt[0] * self.k, pt[1] * self.k)

    def _w(self, w):
        return max(1, int(round(w * self.k)))

    def poly(self, color, pts, width=0):
        pygame.draw.polygon(self.surf, color, [self._p(p) for p in pts], self._w(width) if width else 0)

    def ellipse(self, color, cx, cy, rx, ry, width=0):
        r = pygame.Rect(0, 0, max(1, int(round(2 * rx * self.k))), max(1, int(round(2 * ry * self.k))))
        r.center = (int(round(cx * self.k)), int(round(cy * self.k)))
        pygame.draw.ellipse(self.surf, color, r, self._w(width) if width else 0)

    def circle(self, color, cx, cy, r, width=0):
        self.ellipse(color, cx, cy, r, r, width)

    def line(self, color, a, b, width=1.0):
        pygame.draw.line(self.surf, color, self._p(a), self._p(b), self._w(width))
        if width * self.k >= 3:  # round caps
            for p in (a, b):
                pygame.draw.circle(self.surf, color, self._p(p), width * self.k / 2.0)

    def lines(self, color, pts, width=1.0):
        for a, b in zip(pts, pts[1:]):
            self.line(color, a, b, width)

    def rect(self, color, x, y, w, h):
        pygame.draw.rect(self.surf, color, pygame.Rect(int(x * self.k), int(y * self.k),
                                                       int(math.ceil(w * self.k)), int(math.ceil(h * self.k))))


# ---------------------------------------------------------------- background


def _background(pen, look, rng, g):
    w, h = DESIGN
    scene = SCENE_OF.get(look["accessory"], "village")
    top, bottom = SCENES[scene]
    tint = rng.randint(-6, 6)
    top = tuple(max(0, min(255, c + tint)) for c in top)
    surf = pen.surf
    sh = surf.get_height()
    for y in range(sh):
        t = y / float(sh - 1)
        pygame.draw.line(surf, _mix(top, bottom, t * t * (3 - 2 * t)), (0, y), (surf.get_width(), y))
    far = _mix(top, bottom, 0.55)
    if scene == "water":
        pen.poly(_mix(far, top, 0.25), [(0, 196), (40, 182), (88, 190), (140, 176), (190, 188), (w, 180), (w, 200),
                                        (0, 200)])
        pen.rect(_mix(bottom, (40, 86, 112), 0.45), 0, 198, w, h - 198)
        for _ in range(9):
            x, y = rng.uniform(4, w - 30), rng.uniform(206, 280)
            pen.lines(_light(bottom, 0.15), _arc(x + 10, y, 10, 3, math.pi, 2 * math.pi, 8), 1.4)
    elif scene == "forest":
        pts = [(0, h), (0, 170)] + [(x, 168 - 18 * math.sin(x / 34.0 + tint)) for x in range(0, w + 12, 12)] + [(w, h)]
        pen.poly(_dark(bottom, 0.28), pts)
        for _ in range(10):
            x = rng.uniform(0, w)
            y = 166 - 18 * math.sin(x / 34.0 + tint) + 6
            s = rng.uniform(10, 16)
            pen.poly(_dark(bottom, 0.4), [(x, y - 2.2 * s), (x - s, y + 4), (x + s, y + 4)])
    elif scene == "field":
        pen.poly(_dark(far, 0.18), [(0, 186)] + [(x, 180 - 6 * math.sin(x / 20.0)) for x in range(0, w + 10, 10)]
                 + [(w, 190), (0, 190)])
        pen.rect(_mix(bottom, (120, 150, 80), 0.35), 0, 190, w, h - 190)
        for i in range(1, 9):
            pen.line(_dark(_mix(bottom, (120, 150, 80), 0.35), 0.12), (g["cx"] + (i - 4.5) * 8, 190),
                     (g["cx"] + (i - 4.5) * 60, h), 1.2)
    elif scene == "town":
        wall = _dark(bottom, 0.22)
        pen.rect(wall, 0, 178, w, h - 178)
        for x in range(0, w, 22):
            pen.rect(wall, x, 170, 12, 10)
        pen.poly(_dark(bottom, 0.32), [(4, 150), (70, 150), (60, 138), (14, 138)])
        pen.rect(_dark(bottom, 0.32), 18, 150, 38, 30)
    elif scene == "camp":
        pen.poly(_dark(far, 0.25), [(0, 200), (30, 150), (62, 184), (100, 138), (150, 186), (186, 146), (w, 182),
                                    (w, 210), (0, 210)])
        pen.rect(_dark(bottom, 0.12), 0, 206, w, h - 206)
    else:
        pen.poly(_dark(far, 0.2), [(0, 196)] + [(x, 186 - 10 * math.sin(x / 40.0 + tint)) for x in range(0, w + 12, 12)]
                 + [(w, 200), (0, 200)])
        pen.rect(_dark(bottom, 0.1), 0, 198, w, h - 198)
    # soft light behind the head
    halo = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
    hp = _Pen(halo, pen.k)
    for i, a in enumerate((26, 22, 18)):
        hp.ellipse((255, 246, 226, a), g["cx"], g["cy"] + 6, 88 - i * 14, 92 - i * 14)
    surf.blit(halo, (0, 0))


# ---------------------------------------------------------------- figure


def _geometry(look, rng):
    female = look["gender"] == "female"
    g = {"cx": 114.0, "cy": 120.0}
    g["rx"] = (37.0 if female else 40.5) + rng.uniform(-1.5, 1.5) - (1.0 if look["age"] == "young" else 0)
    g["ry"] = (46.0 if female else 49.0) + rng.uniform(-1.2, 1.2)
    g["eye_dx"] = 16.0 + rng.uniform(-1.0, 1.0)
    g["brow_tilt"] = rng.uniform(-1.5, 2.0)
    g["smile"] = rng.uniform(1.5, 3.5)
    g["skin"] = SKIN[rng.randrange(len(SKIN))]
    g["body_rx"] = 100.0 if female else 112.0
    g["neck"] = 12.5 if female else 15.5
    g["chin"] = 0.22 if female else 0.16
    return g


def _face_pts(g, n=48):
    cx, cy, rx, ry, chin = g["cx"], g["cy"], g["rx"], g["ry"], g["chin"]
    pts = []
    for i in range(n):
        t = 2 * math.pi * i / n
        s = math.sin(t)
        x = cx + rx * math.cos(t) * (1 - chin * max(0.0, s) ** 2)
        pts.append((x, cy + ry * s))
    return pts


def _hair_back(pen, look, g):
    if look["gender"] != "female" or look["headwear"] not in ("none", "bui_toc", "non_la"):
        return
    hair = HAIR[look["hair"]]
    cx, cy, rx, ry = g["cx"], g["cy"], g["rx"], g["ry"]
    pen.ellipse(hair, cx, cy - 2, rx + 8, ry + 6)
    pen.poly(hair, [(cx - rx - 8, cy), (cx + rx + 8, cy), (cx + rx + 14, cy + 78), (cx - rx - 14, cy + 78)])


def _body(pen, look, g):
    cx, skin = g["cx"], g["skin"]
    cloth = CLOTH[look["outfit_color"]]
    outfit = look["outfit"]
    y0 = 192.0
    # neck
    n = g["neck"]
    pen.poly(_dark(skin, 0.1), [(cx - n, 150), (cx + n, 150), (cx + n + 2, y0 + 6), (cx - n - 2, y0 + 6)])
    pen.ellipse(_dark(skin, 0.22), cx, 160, n + 1, 9)
    # torso
    brx = g["body_rx"]
    pen.ellipse(_dark(cloth, 0.12), cx, 314, brx, 124)
    pen.ellipse(cloth, cx - 4, 318, brx - 8, 122)
    trim = _dark(cloth, 0.32)
    if outfit in ("ao_nau", "ao_dai"):
        inner = AO_DAI_INNER if outfit == "ao_dai" else _mix(cloth, (236, 222, 196), 0.45)
        band = (236, 230, 214) if outfit == "ao_dai" else trim
        wide = 13 if outfit == "ao_dai" else 9
        pen.poly(inner, [(cx - 15, y0 - 6), (cx + 15, y0 - 6), (cx, 214)])
        pen.poly(band, [(cx - 22, y0 - 7), (cx - 22 + wide, y0 - 7), (cx + 5, 213), (cx - 5, 217)])
        pen.poly(band, [(cx + 22 - wide, y0 - 7), (cx + 22, y0 - 7), (cx - 50 + wide, 288), (cx - 50, 288)])
        if outfit == "ao_dai":
            pen.line(_dark(cloth, 0.2), (cx + 22, y0 - 7), (cx - 50, 288), 1.4)
            pen.ellipse(_dark(cloth, 0.18), cx - 84, 262, 16, 40)
            pen.ellipse(_dark(cloth, 0.18), cx + 84, 262, 16, 40)
    elif outfit == "ao_ngan":
        pen.poly(_dark(skin, 0.06), [(cx - 18, y0 - 6), (cx + 18, y0 - 6), (cx + 6, y0 + 12), (cx - 6, y0 + 12)])
        pen.lines(trim, _arc(cx, y0 - 6, 22, 18, 0, math.pi, 12), 4.5)
        pen.line(trim, (cx, y0 + 12), (cx, 288), 2.2)
        for y in (232, 258):
            pen.line(trim, (cx - 9, y), (cx + 9, y), 3.0)
            pen.circle(trim, cx, y, 3.2)
    elif outfit == "ao_giap":
        leather = _mix(cloth, LEATHER, 0.65)
        vest = [(cx - 46, 212), (cx - 26, y0 - 2), (cx + 26, y0 - 2), (cx + 46, 212), (cx + 62, 288), (cx - 62, 288)]
        pen.poly(leather, vest)
        rivet = _light(leather, 0.35)
        row = 0
        for y in range(214, 290, 13):
            half = 46 + (y - 212) * 16 / 76.0 - 6
            x = cx - half + (7 if row % 2 else 0)
            while x <= cx + half:
                pen.lines(_dark(leather, 0.35), _arc(x, y, 7, 6, 0, math.pi, 8), 1.4)
                x += 14
            row += 1
        pen.lines(_dark(leather, 0.4), _arc(cx, y0 - 4, 26, 14, 0, math.pi, 12), 4.0)
        for side in (-1, 1):
            pen.ellipse(_dark(leather, 0.12), cx + side * 66, 222, 30, 19)
            pen.ellipse(leather, cx + side * 66, 220, 27, 16)
            for j in range(3):
                pen.circle(rivet, cx + side * (52 + j * 13), 220 + (j - 1) ** 2 * 3, 2.0)
    elif outfit == "ao_tu_than":
        yem = YEM_OLD if look["age"] == "old" else YEM
        pen.poly(_dark(skin, 0.05), [(cx - 22, y0 - 6), (cx + 22, y0 - 6), (cx + 21, y0 + 16), (cx - 21, y0 + 16)])
        pen.poly(yem, [(cx - 22, y0 + 14), (cx + 22, y0 + 14), (cx + 12, 288), (cx - 12, 288)])
        pen.line(_dark(yem, 0.25), (cx - 20, y0 + 14), (cx - 12, y0 - 6), 1.4)
        pen.line(_dark(yem, 0.25), (cx + 20, y0 + 14), (cx + 12, y0 - 6), 1.4)
        for side in (-1, 1):
            pen.poly(trim, [(cx + side * 24, y0 - 8), (cx + side * 32, y0 - 8), (cx + side * 20, 288),
                            (cx + side * 11, 288)])
        pen.line(_dark(cloth, 0.2), (cx - 70, 270), (cx + 70, 270), 1.0)


def _ears(pen, g):
    skin = g["skin"]
    for side in (-1, 1):
        x = g["cx"] + side * (g["rx"] - 2)
        pen.ellipse(_dark(skin, 0.14), x, g["cy"] + 4, 7.5, 12)
        pen.ellipse(_dark(skin, 0.26), x + side * 1.5, g["cy"] + 5, 3, 6)


def _face(pen, look, g):
    cx, cy, skin = g["cx"], g["cy"], g["skin"]
    female, old = look["gender"] == "female", look["age"] == "old"
    pen.poly(skin, _face_pts(g))
    line = _dark(skin, 0.4)
    # cheeks
    blush = _mix(skin, (226, 120, 108), 0.28 if female else 0.12)
    for side in (-1, 1):
        pen.ellipse(blush, cx + side * 23, cy + 18, 9, 6)
    # eyes
    dx = g["eye_dx"]
    ey = cy + 2
    for side in (-1, 1):
        x = cx + side * dx
        pen.ellipse((246, 242, 236), x, ey, 7.2, 4.4)
        pen.circle((44, 32, 28), x + side * 0.4, ey + 0.3, 3.8)
        pen.circle((250, 250, 250), x + side * 0.4 - 1.2, ey - 1.2, 1.1)
        pen.lines(_dark(skin, 0.6), _arc(x, ey + 0.6, 7.6, 5.0, math.pi * 1.05, math.pi * 1.95, 8), 1.8)
        if female:
            pen.line(_dark(skin, 0.6), (x + side * 7.0, ey - 1.6), (x + side * 9.6, ey - 3.6), 1.4)
        if old:
            pen.lines(line, _arc(x, ey + 4.5, 6, 2.5, 0.15 * math.pi, 0.85 * math.pi, 6), 1.0)
            pen.line(line, (x + side * 9, ey - 0.5), (x + side * 12.5, ey - 2.5), 1.0)
            pen.line(line, (x + side * 9, ey + 1.5), (x + side * 12.5, ey + 3), 1.0)
    # brows
    brow = HAIR[look["hair"]] if look["hair"] != "den" else (40, 32, 30)
    if look["hair"] == "bac":
        brow = (196, 192, 186)
    bw = 2.4 if female else 3.6
    by = cy - 10
    for side in (-1, 1):
        inner = (cx + side * 7.5, by + g["brow_tilt"] * 0.5)
        outer = (cx + side * 24, by - 1 - g["brow_tilt"])
        pen.lines(brow, [inner, ((inner[0] + outer[0]) / 2, by - 2.2 - g["brow_tilt"] * 0.4), outer], bw)
    # nose
    pen.lines(_dark(skin, 0.3), [(cx + 1, cy + 6), (cx - 3.5, cy + 19), (cx + 2, cy + 21)], 1.8)
    pen.circle(_dark(skin, 0.18), cx - 5, cy + 20, 1.6)
    pen.circle(_dark(skin, 0.18), cx + 5, cy + 20, 1.6)
    # mouth
    my = cy + 31
    if female:
        lip = _mix(skin, (178, 72, 70), 0.55)
        pen.ellipse(lip, cx, my + 1.2, 7.5, 3.2)
    pen.lines(_dark(skin, 0.55), _arc(cx, my - g["smile"], 9, g["smile"] + 1.2, 0.15 * math.pi, 0.85 * math.pi, 8),
              1.8)
    if old:
        for side in (-1, 1):
            pen.lines(line, [(cx + side * 9, cy + 15), (cx + side * 13, cy + 25), (cx + side * 13, cy + 32)], 1.1)
        pen.lines(line, _arc(cx, cy - 26, 14, 3, math.pi * 1.1, math.pi * 1.9, 8), 1.0)
        pen.lines(line, _arc(cx, cy - 21, 11, 2.5, math.pi * 1.1, math.pi * 1.9, 8), 1.0)


def _beard(pen, look, g):
    kind = look["beard"]
    if kind == "none":
        return
    cx, cy = g["cx"], g["cy"]
    hair = HAIR[look["hair"]]
    hi = _light(hair, 0.18) if look["hair"] == "den" else _dark(hair, 0.12)
    if kind == "dai":
        pts = [(cx - 31, cy + 18), (cx - 18, cy + 36), (cx, cy + 40), (cx + 18, cy + 36), (cx + 31, cy + 18),
               (cx + 28, cy + 50), (cx + 16, cy + 82), (cx, cy + 98), (cx - 16, cy + 82), (cx - 28, cy + 50)]
        pen.poly(hair, pts)
        for i in range(-2, 3):
            pen.line(hi, (cx + i * 7, cy + 48), (cx + i * 4, cy + 84), 1.2)
    elif kind == "chom":
        pen.poly(hair, [(cx - 11, cy + 39), (cx + 11, cy + 39), (cx + 6, cy + 62), (cx, cy + 70), (cx - 6, cy + 62)])
        pen.line(hi, (cx, cy + 44), (cx, cy + 64), 1.0)
    droop = 6 if kind in ("dai", "chom") else 3
    for side in (-1, 1):
        pen.poly(hair, [(cx + side * 1.5, cy + 24.5), (cx + side * 9, cy + 23), (cx + side * 17, cy + 27 + droop),
                        (cx + side * 13, cy + 28 + droop), (cx + side * 8, cy + 27.5), (cx + side * 1.5, cy + 28)])


def _hair_front(pen, look, g):
    cx, cy, rx, ry = g["cx"], g["cy"], g["rx"], g["ry"]
    hair = HAIR[look["hair"]]
    female = look["gender"] == "female"
    outer = _arc(cx, cy - 4, rx + 4, ry + 4, math.pi * 1.0, math.pi * 2.0, 24)
    line = []
    for i in range(25):
        s = math.pi * i / 24.0
        y = cy - 10 - (ry * 0.56) * math.sin(s)
        if female:
            y += 7 * math.exp(-((s - math.pi / 2) / 0.22) ** 2)
        line.append((cx + (rx + 1) * math.cos(s), y))
    pen.poly(hair, outer + line)
    if female and look["headwear"] in ("none", "bui_toc", "non_la"):
        for side in (-1, 1):
            pen.poly(hair, [(cx + side * (rx + 4), cy - 12), (cx + side * (rx - 4), cy - 14), (cx + side * (rx - 3), cy + 30),
                            (cx + side * (rx + 6), cy + 44)])
    if look["headwear"] == "bui_toc" or (look["headwear"] == "none" and not female):
        top = cy - ry - 4
        pen.circle(hair, cx, top, 13 if not female else 15)
        pen.lines(_light(hair, 0.25), _arc(cx, top, 13, 13, math.pi * 1.15, math.pi * 1.6, 6), 1.4)
        pen.line((196, 160, 92), (cx - 18, top + 4), (cx + 18, top - 4), 2.0)


def _headwear(pen, look, g):
    kind = look["headwear"]
    cx, cy, rx, ry = g["cx"], g["cy"], g["rx"], g["ry"]
    if kind == "khan_dong":
        base, hi = KHAN_DONG, (70, 74, 92)
        bottom = [(cx + (rx + 5) * math.cos(s), cy - 28 + 4 * math.sin(s)) for s in
                  [math.pi * i / 16.0 for i in range(17)]]
        top = _arc(cx, cy - ry - 2, rx + 3, 10, math.pi, 2 * math.pi, 16)
        pen.poly(base, [(cx - rx - 5, cy - 28), (cx - rx - 3, cy - ry - 2)] + top + [(cx + rx + 3, cy - ry - 2)] + bottom)
        pen.ellipse(_light(base, 0.12), cx, cy - ry - 2, rx + 1, 8)
        for i in range(1, 4):
            y = cy - 28 - i * ((ry - 26) / 4.0)
            pen.lines(hi, [(cx + (rx + 4) * math.cos(s), y + 3 * math.sin(s)) for s in
                           [math.pi * j / 12.0 for j in range(13)]], 1.3)
        pen.line(hi, (cx - 26, cy - 27), (cx + 5, cy - ry + 1), 2.0)
        pen.line(hi, (cx + 26, cy - 27), (cx - 5, cy - ry + 1), 2.0)
    elif kind == "khan_van":
        base = KHAN_VAN if look["age"] != "old" else KHAN_VAN_OLD
        hi = _light(base, 0.2)
        top = _arc(cx, cy - 12, rx + 8, ry + 2, math.pi, 2 * math.pi, 24)
        edge = [(cx + rx + 8, cy - 12), (cx + rx - 2, cy - 22), (cx + 18, cy - 34), (cx, cy - 25), (cx - 18, cy - 34),
                (cx - rx + 2, cy - 22), (cx - rx - 8, cy - 12)]
        pen.poly(base, top + edge)
        pen.lines(hi, _arc(cx, cy - 22, rx + 2, ry - 12, math.pi * 1.08, math.pi * 1.92, 16), 1.4)
        pen.lines(hi, _arc(cx, cy - 28, rx - 6, ry - 20, math.pi * 1.12, math.pi * 1.88, 16), 1.2)
        pen.line(hi, (cx, cy - 26), (cx - 22, cy - ry - 2), 1.6)
        pen.line(hi, (cx, cy - 26), (cx + 22, cy - ry - 2), 1.6)
    elif kind == "khan_quan":
        base = HEAD_CLOTH[look["outfit_color"]]
        hi, lo = _light(base, 0.18), _dark(base, 0.25)
        top = _arc(cx, cy - 14, rx + 5, ry - 4, math.pi, 2 * math.pi, 24)
        bottom = [(cx + (rx + 5) * math.cos(s), cy - 16 - 12 * math.sin(s)) for s in
                  [math.pi * i / 16.0 for i in range(17)]]
        pen.poly(base, top + bottom)
        for off in (10, 20):
            pen.lines(hi, [(cx + (rx + 2) * math.cos(s), cy - 16 - off - (12 - off * 0.2) * math.sin(s)) for s in
                           [math.pi * (0.08 + 0.84 * i / 12.0) for i in range(13)]], 1.3)
        kx, ky = cx + rx + 3, cy - 30
        pen.poly(lo, [(kx - 2, ky + 2), (kx + 10, ky + 30), (kx + 3, ky + 32), (kx - 5, ky + 6)])
        pen.poly(lo, [(kx, ky), (kx + 16, ky + 22), (kx + 11, ky + 26), (kx - 3, ky + 6)])
        pen.circle(base, kx, ky, 7.5)
        pen.circle(hi, kx - 1.5, ky - 1.5, 2.5)
    elif kind == "non_la":
        apex, by, wd = (cx, cy - ry - 60), cy - 30, 98
        brim = [(cx + wd * math.cos(t), by + 12 * math.sin(t)) for t in [math.pi * i / 24.0 for i in range(25)]]
        pen.poly(STRAW, [apex] + brim)
        pen.poly(_dark(STRAW, 0.12), [apex] + brim[12:])
        for i in range(2, 24, 3):
            pen.line(_dark(STRAW, 0.24), apex, brim[i], 1.1)
        pen.lines(_dark(STRAW, 0.35), brim, 2.6)
        pen.lines(_light(STRAW, 0.3), _arc(cx, by + 2, wd - 8, 9, 0.2 * math.pi, 0.8 * math.pi, 12), 1.0)
    elif kind == "non_chop":
        base = NON_CHOP
        apex, by, wd = (cx, cy - ry - 54), cy - 32, rx + 26
        brim = [(cx + wd * math.cos(t), by + 9 * math.sin(t)) for t in [math.pi * i / 20.0 for i in range(21)]]
        pen.poly(base, [apex] + brim)
        pen.poly(_light(base, 0.14), [apex] + brim[:10])
        pen.lines((150, 52, 42), _arc(cx, by - 8, wd - 12, 7, 0.05 * math.pi, 0.95 * math.pi, 12), 4.0)
        pen.lines(_dark(base, 0.4), brim, 2.4)
        pen.circle(NON_CHOP_RED, apex[0], apex[1] + 2, 6)
        for a in (-0.5, 0.0, 0.5):
            pen.line(NON_CHOP_RED, (apex[0], apex[1] + 4), (apex[0] + 10 * math.sin(a), apex[1] + 16), 1.6)


# ---------------------------------------------------------------- accessories


def _fist(pen, g, x, y):
    """A hand gripping a vertical object at (x, y): four knuckles over the palm, thumb across the front."""
    skin = g["skin"]
    edge = _dark(skin, 0.3)
    pen.ellipse(_dark(skin, 0.18), x, y + 4, 15, 13)
    pen.ellipse(skin, x, y + 3, 14, 12)
    for i in range(4):
        ky = y - 6 + i * 5.2
        pen.ellipse(_light(skin, 0.06), x - 6, ky, 7, 3.4)
        pen.lines(edge, _arc(x - 6, ky, 7, 3.4, 0.1 * math.pi, 0.9 * math.pi, 6), 1.0)
    pen.ellipse(_dark(skin, 0.05), x + 6, y + 2, 6, 9)
    pen.lines(edge, _arc(x + 6, y + 2, 6, 9, -0.4 * math.pi, 0.6 * math.pi, 8), 1.0)


def _accessory_back(pen, look, g):
    kind = look["accessory"]
    if kind == "gay":
        pen.line(_dark(WOOD, 0.1), (30, 70), (36, 288), 7)
        pen.circle(_dark(WOOD, 0.25), 30, 68, 7)
        pen.line(_light(WOOD, 0.2), (28, 82), (32, 200), 1.4)
    elif kind == "giao":
        pen.line(WOOD, (198, 36), (198, 288), 5.5)
        pen.poly(STEEL, [(198, 2), (206, 26), (198, 42), (190, 26)])
        pen.line(_dark(STEEL, 0.3), (198, 6), (198, 38), 1.2)
        pen.poly((178, 50, 42), [(191, 42), (205, 42), (210, 62), (198, 56), (186, 62)])
    elif kind == "kiem":
        pen.line((60, 44, 34), (176, 196), (196, 128), 7)
        pen.line(HILT, (184, 140), (208, 148), 4.5)
        pen.circle(HILT, 199, 118, 4.5)
        pen.line((140, 52, 44), (198, 118), (190, 108), 2.0)
    elif kind == "cung":
        bow = [(40 - 30 * math.sin(math.pi * i / 20.0), 40 + 248 * i / 20.0) for i in range(21)]
        pen.lines(_dark(WOOD, 0.2), bow, 5)
        pen.line((226, 220, 200), (40, 40), (40, 288), 1.2)
        for i in range(3):
            x = 186 + i * 9
            pen.line(WOOD, (x, 170), (x + 6, 70), 2.0)
            pen.poly((214, 206, 190), [(x + 6, 70), (x + 1, 84), (x + 10, 84)])
    elif kind == "co":
        pen.line(WOOD, (190, 10), (190, 288), 5)
        cloth = FLAG
        pts = [(192, 14)] + [(192 + 36 * i / 8.0, 14 + 4 * math.sin(i)) for i in range(9)] + \
              [(228, 80)] + [(192 + 36 * (8 - i) / 8.0, 76 + 4 * math.sin(8 - i)) for i in range(9)]
        pen.poly(cloth, pts)
        pen.lines(FLAG_GOLD, pts[1:10], 2.0)
        pen.circle(FLAG_GOLD, 212, 46, 9, 2.4)
        pen.circle(FLAG_GOLD, 190, 8, 4)
    elif kind == "mai_cheo":
        pen.line(WOOD, (200, 60), (178, 288), 6)
        pen.poly(_light(WOOD, 0.1), [(203, 4), (214, 12), (210, 62), (200, 70), (196, 58), (198, 12)])
        pen.line(_dark(WOOD, 0.25), (206, 14), (202, 62), 1.2)
    elif kind == "bo_cui":
        # a bundle of short logs carried on the back: thick sticks with pale cut ends, tied twice
        ends = []
        for i in range(6):
            col = _mix(WOOD, (96, 70, 46), (i % 3) / 3.0)
            a, b = (-6 + i * 8, 250 - i * 2), (40 + i * 9, 140 + (i % 2) * 6)
            pen.line(_dark(col, 0.25), a, b, 11)
            pen.line(col, a, b, 9)
            ends.append(b)
        for x, y in ends:
            pen.circle((214, 182, 128), x, y, 4.6)
            pen.circle(_dark((214, 182, 128), 0.25), x, y, 4.6, 1.0)
            pen.circle(_dark((214, 182, 128), 0.25), x, y, 1.6)
        for t in (0.45, 0.75):
            pen.line((70, 50, 36), (-6 + 46 * t - 8, 250 - 110 * t), (34 + 54 * t + 6, 250 - 106 * t + 8), 3.2)


def _accessory_front(pen, look, g):
    kind = look["accessory"]
    if kind == "gay":
        _fist(pen, g, 36, 266)
    elif kind == "giao":
        _fist(pen, g, 198, 266)
    elif kind == "luoi":
        rope = ROPE
        for i in range(5):
            pen.lines(rope, [(6 + 6 * i, 212 + 15 * i), (40, 222 + 15 * i), (78 + 3 * i, 232 + 16 * i)], 1.4)
        for j in range(6):
            x = 8 + j * 13
            pen.line(rope, (x, 210 + j * 3), (x + 10, 288), 1.4)
        for i in range(5):
            pen.circle(FLOAT, 10 + i * 16, 208 + i * 5, 4.5)
    elif kind == "mai_cheo":
        _fist(pen, g, 182, 264)
    elif kind == "riu":
        pen.line(WOOD, (150, 288), (204, 160), 6)
        pen.poly(STEEL, [(196, 150), (218, 140), (224, 168), (206, 176)])
        pen.line(_dark(STEEL, 0.35), (218, 141), (224, 167), 2.0)
        _fist(pen, g, 164, 262)
    elif kind == "bo_lua":
        gold, stem = GOLD, (176, 160, 72)
        for i in range(9):
            a = -0.55 + 1.1 * i / 8.0
            tip = (44 + 74 * math.sin(a), 288 - 96 - 10 * math.cos(a * 2))
            pen.line(stem, (44, 288), tip, 2.0)
            for k in range(4):
                pen.ellipse(gold, tip[0] + 3 * k * math.sin(a + 0.6), tip[1] + 5 * k, 2.6, 4.2)
        pen.line((150, 110, 62), (34, 262), (54, 262), 4.0)
        _fist(pen, g, 44, 270)
    elif kind == "gio":
        base = BASKET
        pen.lines(_dark(base, 0.2), _arc(42, 240, 30, 30, math.pi, 2 * math.pi, 12), 3)
        pen.ellipse(_dark(base, 0.15), 42, 262, 38, 26)
        pen.ellipse(base, 42, 260, 36, 24)
        for i in range(-3, 4):
            pen.line(_dark(base, 0.25), (42 + i * 10, 240), (42 + i * 9, 282), 1.2)
        for j in range(3):
            pen.lines(_dark(base, 0.2), _arc(42, 248 + j * 11, 35, 6, 0.05 * math.pi, 0.95 * math.pi, 10), 1.2)
        pen.ellipse(_dark(base, 0.3), 42, 240, 36, 7, 2)
    elif kind == "am_tra":
        clay = CLAY
        pen.lines(_dark(clay, 0.2), _arc(158, 252, 14, 16, 0.5 * math.pi, 1.5 * math.pi, 10), 4)
        pen.poly(_dark(clay, 0.1), [(204, 252), (224, 228), (228, 232), (210, 262)])
        pen.ellipse(_dark(clay, 0.2), 184, 262, 30, 24)
        pen.ellipse(clay, 182, 259, 28, 22)
        pen.ellipse(_light(clay, 0.2), 182, 238, 16, 5)
        pen.circle(_dark(clay, 0.3), 182, 232, 4)
        pen.lines(_light(clay, 0.3), _arc(174, 256, 14, 12, 1.1 * math.pi, 1.45 * math.pi, 6), 2.0)
        _fist(pen, g, 150, 252)
    elif kind == "sach":
        cover, page = BOOK, (238, 228, 204)
        pts = [(18, 236), (92, 222), (100, 276), (26, 290)]
        pen.poly(_dark(cover, 0.2), [(p[0] + 2, p[1] + 4) for p in pts])
        pen.poly(cover, pts)
        pen.poly(page, [(26, 242), (84, 230), (90, 270), (32, 282)])
        for i in range(4):
            pen.line(_dark(page, 0.35), (36 + i * 2, 252 + i * 7 - 6), (78 + i * 2, 244 + i * 7 - 6), 1.2)
        for i in range(4):
            pen.circle((226, 196, 120), 22 + i * 1.6, 246 + i * 11, 1.8)
    elif kind == "but_long":
        pen.line(BRUSH, (190, 286), (198, 196), 5)
        pen.poly((40, 36, 36), [(196, 198), (202, 198), (203, 182), (199, 170), (195, 182)])
        pen.line((176, 52, 44), (191, 276), (193, 252), 1.4)
        _fist(pen, g, 191, 262)
    elif kind == "tu_va":
        # buffalo-horn trumpet: a curved, tapering horn (wide bell at the bottom, dark mouthpiece at the top)
        ivory = IVORY
        n = 14
        outer, inner = [], []
        for i in range(n + 1):
            t = i / float(n)
            x, y = 14 + 62 * t, 282 - 70 * t - 26 * math.sin(math.pi * t)
            r = 13 * (1 - t) + 3
            outer.append((x - r * 0.55, y - r * 0.85))
            inner.append((x + r * 0.55, y + r * 0.85))
        pen.poly(_dark(ivory, 0.18), [(p[0] + 2, p[1] + 3) for p in outer + inner[::-1]])
        pen.poly(ivory, outer + inner[::-1])
        pen.poly((72, 52, 40), outer[-4:] + inner[-4:][::-1])
        for j in (4, 7):
            pen.line((150, 62, 46), outer[j], inner[j], 3.0)
        pen.ellipse(_dark(ivory, 0.35), 14, 282, 9, 11)
        pen.ellipse((60, 44, 34), 14, 282, 6, 8)
        _fist(pen, g, 44, 262)


# ---------------------------------------------------------------- public API


def _render(name, title, appearance, size):
    look = resolve(name, title, appearance)
    rng = random.Random("npc:" + _norm(name))
    w, h = int(size[0]), int(size[1])
    k = SUPERSAMPLE * min(w / float(DESIGN[0]), h / float(DESIGN[1]))
    big = pygame.Surface((int(math.ceil(DESIGN[0] * k)), int(math.ceil(DESIGN[1] * k))))
    pen = _Pen(big, k)
    g = _geometry(look, rng)
    _background(pen, look, rng, g)
    _accessory_back(pen, look, g)
    _hair_back(pen, look, g)
    _body(pen, look, g)
    _ears(pen, g)
    _face(pen, look, g)
    _beard(pen, look, g)
    _hair_front(pen, look, g)
    _headwear(pen, look, g)
    _accessory_front(pen, look, g)
    sw, sh = int(round(DESIGN[0] * k / SUPERSAMPLE)), int(round(DESIGN[1] * k / SUPERSAMPLE))
    try:
        art = pygame.transform.smoothscale(big, (sw, sh))
    except (ValueError, pygame.error):
        art = pygame.transform.scale(big, (sw, sh))
    out = pygame.Surface((w, h), pygame.SRCALPHA)
    out.fill((0, 0, 0, 0))
    out.blit(art, ((w - sw) // 2, (h - sh) // 2))
    mask = pygame.Surface((w, h), pygame.SRCALPHA)
    mask.fill((0, 0, 0, 0))
    pygame.draw.rect(mask, (255, 255, 255, 255), mask.get_rect(), border_radius=RADIUS)
    out.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
    return out


def portrait(npc, size=DESIGN):
    """Cached portrait Surface (SRCALPHA, rounded corners) of `npc` (content.models.Npc), or None on failure."""
    global last_error
    appearance = tuple(getattr(npc, "appearance", ()) or ())
    key = (getattr(npc, "name", ""), getattr(npc, "title", ""), appearance, (int(size[0]), int(size[1])))
    if key in _CACHE:
        return _CACHE[key]
    try:
        surf = _render(key[0], key[1], appearance, key[3])
    except Exception as exc:  # never crash the dialogue: the caller falls back to the initials placeholder
        last_error = exc
        surf = None
    if len(_CACHE) >= _CACHE_MAX:
        _CACHE.clear()
    _CACHE[key] = surf
    return surf


def clear_cache():
    _CACHE.clear()
