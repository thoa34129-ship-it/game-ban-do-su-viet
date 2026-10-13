"""A* over the land-mask grid (§B11.4). Pure.

8-connected (a diagonal step only if both orthogonal neighbours are land), octile heuristic, at most 20,000
expansions. A non-land target snaps to the nearest land cell within 3 cells. The cell path is smoothed by
line-of-sight string pulling over the mask.
"""

import heapq
import math

from logic.geo import CELL, cell_center, cell_of, is_land, nearest_land

MAX_EXPANSIONS = 20000
SNAP_CELLS = 3
SQRT2 = math.sqrt(2.0)
_STEPS = [(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)]


def _octile(a, b):
    dx, dy = abs(a[0] - b[0]), abs(a[1] - b[1])
    return (dx + dy) + (SQRT2 - 2.0) * min(dx, dy)


def astar_cells(mask, start, goal, max_expansions=MAX_EXPANSIONS):
    """List of cells from start to goal (inclusive) or None."""
    if not mask.is_land_cell(*start) or not mask.is_land_cell(*goal):
        return None
    if start == goal:
        return [start]
    open_heap = [(_octile(start, goal), 0.0, start)]
    came = {start: None}
    g = {start: 0.0}
    expansions = 0
    while open_heap:
        _, gc, cur = heapq.heappop(open_heap)
        if gc > g.get(cur, float("inf")):
            continue
        if cur == goal:
            path = []
            while cur is not None:
                path.append(cur)
                cur = came[cur]
            return path[::-1]
        expansions += 1
        if expansions > max_expansions:
            return None
        cx, cy = cur
        for dx, dy in _STEPS:
            nx, ny = cx + dx, cy + dy
            if not mask.is_land_cell(nx, ny):
                continue
            if dx and dy and not (mask.is_land_cell(cx + dx, cy) and mask.is_land_cell(cx, cy + dy)):
                continue  # corner rule
            ng = gc + (SQRT2 if dx and dy else 1.0)
            if ng < g.get((nx, ny), float("inf")):
                g[(nx, ny)] = ng
                came[(nx, ny)] = cur
                heapq.heappush(open_heap, (ng + _octile((nx, ny), goal), ng, (nx, ny)))
    return None


def line_of_sight(mask, a, b, step=CELL / 4.0):
    """True if every sample along a->b (every `step` px) is on land."""
    dist = math.hypot(b[0] - a[0], b[1] - a[1])
    n = max(1, int(math.ceil(dist / step)))
    for i in range(n + 1):
        t = i / n
        if not is_land(mask, a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t):
            return False
    return True


def string_pull(mask, points):
    if len(points) <= 2:
        return list(points)
    out = [points[0]]
    i = 0
    while i < len(points) - 1:
        j = len(points) - 1
        while j > i + 1 and not line_of_sight(mask, points[i], points[j]):
            j -= 1
        out.append(points[j])
        i = j
    return out


def find_path(mask, start_px, goal_px, max_expansions=MAX_EXPANSIONS, snap_cells=SNAP_CELLS):
    """Waypoints (world px) from start to goal, excluding the start point; None if unreachable.

    The last waypoint is goal_px if it is on land, else the snapped land point."""
    start = nearest_land(mask, start_px[0], start_px[1], snap_cells)
    goal = nearest_land(mask, goal_px[0], goal_px[1], snap_cells)
    if start is None or goal is None:
        return None
    cells = astar_cells(mask, cell_of(*start), cell_of(*goal), max_expansions)
    if cells is None:
        return None
    pts = [tuple(start)] + [cell_center(*c) for c in cells[1:-1]] + [tuple(goal)]
    if len(cells) == 1:
        pts = [tuple(start), tuple(goal)]
    return string_pull(mask, pts)[1:]
