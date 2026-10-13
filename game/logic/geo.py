"""Map projection and land mask (§B11.4, M2).

The projection (K, lon0, lat0) is read from the map file; nothing here hard-codes K. Node world position =
project(lon, lat) + map_offset. Only build_land_mask imports pygame (lazily); everything else is pure.
"""

import math
from collections import deque
from dataclasses import dataclass

CELL = 16                 # land-mask cell size in world px
WORLD_LON_MAX = 117.5     # east edge of the world (limits.RANGES lon max)
WORLD_LAT_MIN = 6.5       # south edge of the world (limits.RANGES lat min)


@dataclass(frozen=True)
class Projection:
    K: float
    lon0: float
    lat0: float

    @classmethod
    def from_map(cls, map_geo):
        p = map_geo["projection"]
        return cls(K=float(p["K"]), lon0=float(p["lon0"]), lat0=float(p["lat0"]))

    def project(self, lon, lat):
        return ((lon - self.lon0) * self.K, (self.lat0 - lat) * self.K)

    def unproject(self, x, y):
        return (self.lon0 + x / self.K, self.lat0 - y / self.K)

    def world_size(self):
        return (
            int(round((WORLD_LON_MAX - self.lon0) * self.K)),
            int(round((self.lat0 - WORLD_LAT_MIN) * self.K)),
        )


def node_world_pos(location, proj):
    """World px of a location node: project(lon, lat) + map_offset (M2). Accepts a Location or a dict."""
    if isinstance(location, dict):
        lon, lat, off = location["lon"], location["lat"], location["map_offset"]
    else:
        lon, lat, off = location.lon, location.lat, location.map_offset
    x, y = proj.project(lon, lat)
    return (x + off[0], y + off[1])


class GridMask:
    """Pure land mask over CELL-sized cells. `cells[row][col]` is truthy for land."""

    def __init__(self, cols, rows, getter):
        self.cols = cols
        self.rows = rows
        self._get = getter

    @classmethod
    def from_rows(cls, rows):
        data = [[bool(c) for c in r] for r in rows]
        return cls(len(data[0]) if data else 0, len(data), lambda cx, cy: data[cy][cx])

    def is_land_cell(self, cx, cy):
        if cx < 0 or cy < 0 or cx >= self.cols or cy >= self.rows:
            return False
        return bool(self._get(cx, cy))


def _cell_points(points, proj):
    out = []
    for lon, lat in points:
        x, y = proj.project(lon, lat)
        out.append((int(math.floor(x / CELL)), int(math.floor(y / CELL))))
    return out


def build_land_mask(map_geo, proj):
    """Rasterize the mainland + walkable islands at 1/CELL scale and return a GridMask backed by pygame.mask."""
    import pygame

    w, h = proj.world_size()
    cols, rows = int(math.ceil(w / CELL)), int(math.ceil(h / CELL))
    surf = pygame.Surface((cols, rows), pygame.SRCALPHA)
    surf.fill((0, 0, 0, 0))
    polys = [map_geo["mainland"]] + [i["points"] for i in map_geo.get("islands", []) if i.get("walkable")]
    for pts in polys:
        cp = _cell_points(pts, proj)
        if len(cp) >= 3:
            pygame.draw.polygon(surf, (255, 255, 255, 255), cp)
            # The scanline fill can drop thin spikes and right-edge vertices; the outline keeps every coast cell.
            pygame.draw.polygon(surf, (255, 255, 255, 255), cp, 1)
    mask = pygame.mask.from_surface(surf, 127)
    return GridMask(cols, rows, lambda cx, cy: mask.get_at((cx, cy)))


def cell_of(x, y):
    return (int(math.floor(x / CELL)), int(math.floor(y / CELL)))


def cell_center(cx, cy):
    return (cx * CELL + CELL / 2.0, cy * CELL + CELL / 2.0)


def is_land(mask, x, y):
    cx, cy = cell_of(x, y)
    return mask.is_land_cell(cx, cy)


def nearest_land(mask, x, y, max_cells=6):
    """(x, y) itself if on land, else the centre of the nearest land cell within max_cells (BFS, 8-connected
    rings, ties broken by px distance), else None."""
    cx, cy = cell_of(x, y)
    if mask.is_land_cell(cx, cy):
        return (x, y)
    seen = {(cx, cy)}
    queue = deque([(cx, cy, 0)])
    best = None
    best_ring = None
    while queue:
        qx, qy, d = queue.popleft()
        if best_ring is not None and d > best_ring:
            break
        if d > 0 and mask.is_land_cell(qx, qy):
            px, py = cell_center(qx, qy)
            dist = (px - x) ** 2 + (py - y) ** 2
            if best is None or dist < best[0]:
                best = (dist, (px, py))
                best_ring = d
            continue
        if d >= max_cells:
            continue
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                n = (qx + dx, qy + dy)
                if n not in seen:
                    seen.add(n)
                    queue.append((n[0], n[1], d + 1))
    return best[1] if best else None
