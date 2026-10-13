"""Pre-rendered world map (§B11.4, M2).

The map is drawn once into a Surface sized from the map file's projection (160 px/degree -> 2560x2768): sea gradient
with seeded waves (random.Random(938)), a muted neighbour backdrop, the mainland with coast lines, seeded
hill/forest dots, islands, the Hoàng Sa / Trường Sa dot clusters with a dashed boundary and bold labels, the
sea/gulf/neighbour labels and the credit. Each frame blits only the camera viewport.
If the Surface cannot be allocated, the renderer falls back to K=120 and logs "[map] reduced scale"; callers
must then use `renderer.proj` (and the mask built from it) for every position.
"""

import math
import random

import pygame

from core import config
from logic.geo import Projection, build_land_mask, is_land
from ui import text, theme

REDUCED_K = 120.0
MINIMAP_SIZE = (220, 238)
SEA_WAVE = (70, 124, 168)
COAST_HIGHLIGHT = (232, 216, 172)
NEIGHBOR_COAST = (150, 142, 122)
FOREST = (122, 146, 86)
HILL = (150, 128, 90)
DOT_LAND = (214, 196, 146)

# Coarse neighbour backdrop (China incl. Guangxi/Guangdong coast, Laos, Cambodia, Thailand), lon/lat.
# Its eastern edge runs inside Vietnam; the mainland is drawn on top, so only neighbour land stays visible.
NEIGHBORS = [
    [(101.5, 23.8), (117.5, 23.8), (117.5, 23.4), (116.0, 22.8), (114.2, 22.3), (113.0, 22.1), (111.5, 21.5),
     (110.5, 21.2), (110.5, 20.4), (110.2, 20.25), (109.9, 20.6), (109.7, 21.4), (109.1, 21.5), (108.6, 21.75),
     (108.35, 21.62), (107.98, 21.55), (107.5, 21.6), (106.5, 21.7), (105.5, 21.0), (105.3, 19.5), (105.6, 18.4),
     (106.3, 17.5), (106.9, 16.8), (107.6, 16.2), (107.9, 15.6), (108.2, 15.0), (108.2, 14.0), (108.0, 13.0),
     (107.5, 11.5), (106.2, 10.9), (105.2, 10.0), (104.45, 10.4),
     (104.2, 10.6), (103.5, 10.6), (103.0, 11.4), (102.5, 12.0), (102.1, 12.5), (101.5, 12.7)],
    # Hainan
    [(108.6, 19.2), (108.7, 18.5), (109.5, 18.2), (110.1, 18.4), (111.0, 19.6), (110.6, 20.1), (109.6, 20.0),
     (109.0, 19.8)],
]

LABEL_SIZES = {"large": 44, "medium": 28, "small": 24}

_ITALIC = {}
_CACHE = {}


def _italic_font(size):
    f = _ITALIC.get(size)
    if f is None:
        try:
            f = pygame.font.Font(config.FONT_REGULAR, size)
        except (OSError, pygame.error):
            f = pygame.font.Font(None, size)
        f.set_italic(True)
        _ITALIC[size] = f
    return f


def _dashed(surf, color, pts, dash=10, gap=8, width=2):
    on, left = True, float(dash)
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        seg = math.hypot(x2 - x1, y2 - y1)
        pos = 0.0
        while pos < seg:
            step = min(left, seg - pos)
            if on:
                a = pos / seg
                b = (pos + step) / seg
                pygame.draw.line(surf, color, (x1 + (x2 - x1) * a, y1 + (y2 - y1) * a),
                                 (x1 + (x2 - x1) * b, y1 + (y2 - y1) * b), width)
            pos += step
            left -= step
            if left <= 0:
                on = not on
                left = float(dash if on else gap)


def _rounded_rect_points(rect, r):
    pts = []
    corners = [
        (rect.right - r, rect.top + r, -90), (rect.right - r, rect.bottom - r, 0),
        (rect.left + r, rect.bottom - r, 90), (rect.left + r, rect.top + r, 180),
    ]
    for cx, cy, start in corners:
        for d in range(0, 91, 10):
            a = math.radians(start + d)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    pts.append(pts[0])
    return pts


class MapRenderer:
    def __init__(self, map_geo, proj=None, force_reduced=False):
        self.map_geo = map_geo
        self.proj = proj or Projection.from_map(map_geo)
        self.reduced = False
        self.surface = self._allocate(force_reduced)
        self.size = self.surface.get_size()
        self.mask = build_land_mask(map_geo, self.proj)
        self._render()
        if pygame.display.get_surface() is not None:
            self.surface = self.surface.convert()
        self._minimap = None

    def _allocate(self, force_reduced):
        try:
            if force_reduced:
                raise pygame.error("forced")
            return pygame.Surface(self.proj.world_size())
        except (pygame.error, MemoryError, ValueError):
            print("[map] reduced scale")
            self.reduced = True
            self.proj = Projection(REDUCED_K, self.proj.lon0, self.proj.lat0)
            return pygame.Surface(self.proj.world_size())

    # ------------------------------------------------------------------ drawing helpers

    def _px(self, points):
        return [self.proj.project(lon, lat) for lon, lat in points]

    def _scale(self, v):
        return max(1, int(round(v * self.proj.K / 160.0)))

    def _render(self):
        surf = self.surface
        w, h = self.size
        # sea gradient
        column = pygame.Surface((1, 256))
        for i in range(256):
            t = i / 255.0
            column.set_at((0, i), tuple(int(a + (b - a) * t) for a, b in zip(config.SEA_TOP, config.SEA_BOTTOM)))
        surf.blit(pygame.transform.scale(column, (w, h)), (0, 0))
        rng = random.Random(938)
        # waves
        for _ in range(int(1400 * (w * h) / (2560 * 2768))):
            x, y = rng.randrange(0, w), rng.randrange(0, h)
            pygame.draw.arc(surf, SEA_WAVE, pygame.Rect(x, y, self._scale(18), self._scale(8)), 0.3, 2.8, 2)
        # neighbours
        for poly in NEIGHBORS:
            pts = self._px(poly)
            pygame.draw.polygon(surf, theme.NEIGHBOR_LAND, pts)
            pygame.draw.polygon(surf, NEIGHBOR_COAST, pts, 2)
        # mainland
        main = self._px(self.map_geo["mainland"])
        pygame.draw.polygon(surf, config.LAND, main)
        pygame.draw.polygon(surf, config.LAND_COAST, main, 3)
        pygame.draw.lines(surf, COAST_HIGHLIGHT, True, [(x + 1, y + 1) for x, y in main], 1)
        # hill / forest dots on land (seeded)
        placed = 0
        for _ in range(6000):
            if placed >= 900:
                break
            x, y = rng.uniform(0, w), rng.uniform(0, h)
            if not is_land(self.mask, x, y):
                continue
            placed += 1
            if rng.random() < 0.6:
                pygame.draw.circle(surf, FOREST, (int(x), int(y)), rng.choice((2, 3, 3, 4)))
            else:
                s = self._scale(6)
                pygame.draw.lines(surf, HILL, False, [(x - s, y + s * 0.6), (x, y - s * 0.6), (x + s, y + s * 0.6)], 2)
        # islands
        for isl in self.map_geo.get("islands", []):
            pts = self._px(isl["points"])
            if len(pts) >= 3:
                pygame.draw.polygon(surf, config.LAND, pts)
                pygame.draw.polygon(surf, config.LAND_COAST, pts, 2)
        # archipelagos: dot clusters + dashed rounded boundary + bold label
        for arch in self.map_geo.get("archipelagos", []):
            centers = []
            for isl in arch.get("islands", []):
                x, y = self.proj.project(*isl["lonlat"])
                r = max(2, self._scale(int(isl.get("r_px", 3))))
                pygame.draw.circle(surf, config.LAND, (int(x), int(y)), r)
                pygame.draw.circle(surf, config.LAND_COAST, (int(x), int(y)), r, 1)
                centers.append((x, y))
            if centers:
                xs, ys = [c[0] for c in centers], [c[1] for c in centers]
                box = pygame.Rect(int(min(xs)), int(min(ys)), int(max(xs) - min(xs)) + 1, int(max(ys) - min(ys)) + 1)
                box.inflate_ip(self._scale(56), self._scale(56))
                _dashed(surf, theme.MAP_LABEL, _rounded_rect_points(box, self._scale(22)))
            lx, ly = self.proj.project(*arch["label_lonlat"])
            text.draw_outlined(surf, arch["label"], (lx, ly), theme.FONT_BODY + 2, theme.MAP_LABEL,
                               theme.MAP_LABEL_OUTLINE, "bold")
        # labels
        for lab in self.map_geo.get("labels", []):
            x, y = self.proj.project(*lab["lonlat"])
            size = LABEL_SIZES.get(lab.get("size"), 24)
            if lab.get("size") == "small":
                text.draw(surf, lab["text"], (x, y), size, theme.NEIGHBOR_TEXT, "bold", anchor="center")
            else:
                f = _italic_font(size)
                back = f.render(lab["text"], True, theme.MAP_LABEL_OUTLINE)
                rect = back.get_rect(center=(int(x), int(y)))
                for dx, dy in ((-2, 0), (2, 0), (0, -2), (0, 2)):
                    surf.blit(back, rect.move(dx, dy))
                surf.blit(f.render(lab["text"], True, theme.MAP_LABEL), rect)
        # credit (bottom-left)
        credit = self.map_geo.get("credit", "")
        if credit:
            lines = text.wrap(credit, theme.FONT_SMALL, 820)
            y = h - 20 - len(lines) * (text.line_height(theme.FONT_SMALL) + 2)
            for line in lines:
                text.draw_outlined(surf, line, (20, y), theme.FONT_SMALL, theme.MAP_LABEL, theme.MAP_LABEL_OUTLINE,
                                   anchor="topleft", width=1)
                y += text.line_height(theme.FONT_SMALL) + 2

    def minimap(self, size=MINIMAP_SIZE):
        if self._minimap is None or self._minimap.get_size() != tuple(size):
            try:
                self._minimap = pygame.transform.smoothscale(self.surface, size)
            except (ValueError, pygame.error):
                self._minimap = pygame.transform.scale(self.surface, size)
        return self._minimap


class World:
    """Everything the world map scene needs, built once per process: surface, projection, mask, minimap."""

    def __init__(self, map_geo, force_reduced=False):
        self.renderer = MapRenderer(map_geo, force_reduced=force_reduced)
        self.proj = self.renderer.proj
        self.mask = self.renderer.mask
        self.surface = self.renderer.surface
        self.size = self.renderer.size
        self.minimap = self.renderer.minimap(MINIMAP_SIZE)


def get_world(map_geo):
    p = map_geo["projection"]
    key = (float(p["K"]), float(p["lon0"]), float(p["lat0"]), len(map_geo["mainland"]))
    world = _CACHE.get(key)
    if world is None:
        world = _CACHE[key] = World(map_geo)
    return world
