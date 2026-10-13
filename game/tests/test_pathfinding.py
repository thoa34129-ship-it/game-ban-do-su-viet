import math

from logic import geo, pathfinding

# 1 = land. A wall (column 3) with a gap at the bottom row.
GRID = [
    [1, 1, 1, 0, 1, 1],
    [1, 1, 1, 0, 1, 1],
    [1, 1, 1, 0, 1, 1],
    [1, 1, 1, 1, 1, 1],
]


def _mask(rows=GRID):
    return geo.GridMask.from_rows(rows)


def _walk_ok(mask, start, path):
    pts = [start] + path
    for a, b in zip(pts, pts[1:]):
        assert pathfinding.line_of_sight(mask, a, b), (a, b)


def test_path_around_wall():
    mask = _mask()
    start, goal = geo.cell_center(0, 0), geo.cell_center(5, 0)
    path = pathfinding.find_path(mask, start, goal)
    assert path is not None and path[-1] == goal
    _walk_ok(mask, start, path)
    assert any(p[1] >= 3 * geo.CELL for p in path)  # went through the gap


def test_straight_line_is_pulled_to_one_segment():
    mask = _mask()
    start, goal = geo.cell_center(0, 0), geo.cell_center(2, 2)
    assert pathfinding.find_path(mask, start, goal) == [goal]


def test_corner_rule_blocks_diagonal_squeeze():
    rows = [[1, 0], [0, 1]]
    assert pathfinding.astar_cells(_mask(rows), (0, 0), (1, 1)) is None


def test_blocked_target_snaps_within_three_cells():
    mask = _mask()
    start = geo.cell_center(0, 0)
    sea_goal = geo.cell_center(3, 0)  # wall cell, land 1 cell away
    path = pathfinding.find_path(mask, start, sea_goal)
    assert path is not None and geo.is_land(mask, *path[-1])


def test_target_too_far_from_land_is_none():
    rows = [[1] + [0] * 9]
    mask = _mask(rows)
    assert pathfinding.find_path(mask, geo.cell_center(0, 0), geo.cell_center(9, 0)) is None


def test_no_path_between_islands():
    rows = [[1, 0, 0, 0, 0, 1]]
    assert pathfinding.find_path(_mask(rows), geo.cell_center(0, 0), geo.cell_center(5, 0)) is None


def test_expansion_limit():
    rows = [[1] * 60 for _ in range(60)]
    mask = _mask(rows)
    assert pathfinding.astar_cells(mask, (0, 0), (59, 59), max_expansions=10) is None
    cells = pathfinding.astar_cells(mask, (0, 0), (59, 59))
    assert cells is not None and len(cells) == 60


def test_real_map_path(land_mask, projection):
    a = projection.project(105.84, 21.03)
    b = projection.project(105.78, 19.81)
    path = pathfinding.find_path(land_mask, a, b)
    assert path is not None
    assert math.hypot(path[-1][0] - b[0], path[-1][1] - b[1]) < 1e-6
