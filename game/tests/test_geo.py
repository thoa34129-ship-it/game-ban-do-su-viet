import math
from pathlib import Path

from logic import geo, pathfinding, unlocks

# §B11.4 anchors (lon, lat); the mainland outline passes through them.
ANCHORS = {
    "a_pa_chai": (102.14, 22.40), "lung_cu": (105.32, 23.37), "mong_cai": (107.97, 21.54),
    "hai_phong": (106.75, 20.70), "kim_son": (106.10, 19.95), "dong_hoi": (106.62, 17.48),
    "da_nang": (108.22, 16.07), "quy_nhon": (109.22, 13.78), "mui_doi": (109.46, 12.65),
    "phan_thiet": (108.10, 10.93), "vung_tau": (107.08, 10.35), "mui_ca_mau": (104.72, 8.60),
    "ha_tien": (104.48, 10.38), "nga_ba_dong_duong": (107.55, 14.72), "lao_bao": (106.60, 16.62),
}

INTERACT_RADIUS = 56


def test_projection_read_from_map(map_geo, projection):
    p = map_geo["projection"]
    assert (projection.K, projection.lon0, projection.lat0) == (p["K"], p["lon0"], p["lat0"])
    assert projection.project(p["lon0"], p["lat0"]) == (0.0, 0.0)
    x, y = projection.project(102.5, 22.8)
    assert math.isclose(x, p["K"]) and math.isclose(y, p["K"])
    if p["K"] == 160:
        assert projection.world_size() == (2560, 2768)


def test_projection_follows_map_file_k():
    proj = geo.Projection.from_map({"projection": {"K": 120, "lon0": 101.5, "lat0": 23.8}})
    assert proj.world_size() == (1920, 2076)


def test_no_hard_coded_k_in_game_code():
    for path in Path(".").rglob("*.py"):
        if "tests" in path.parts or "build" in path.parts:
            continue
        text = path.read_text(encoding="utf-8")
        assert "K = 160" not in text and "K=160" not in text, path


def test_node_world_pos_includes_offset(content, projection):
    loc = content.chapters[0].location_by_id["l1_dai_la"]
    x, y = projection.project(loc.lon, loc.lat)
    assert geo.node_world_pos(loc, projection) == (x + loc.map_offset[0], y + loc.map_offset[1])
    assert geo.node_world_pos({"lon": loc.lon, "lat": loc.lat, "map_offset": [5, -5]}, projection) == (x + 5, y - 5)


def test_exact_labels(map_geo):
    labels = {a["id"]: a["label"] for a in map_geo["archipelagos"]}
    assert labels["hoang_sa"] == "Quần đảo Hoàng Sa (Việt Nam)"
    assert labels["truong_sa"] == "Quần đảo Trường Sa (Việt Nam)"
    texts = [lab["text"] for lab in map_geo["labels"]]
    assert "Biển Đông" in texts


def test_anchors_on_land(land_mask, projection):
    for key, (lon, lat) in ANCHORS.items():
        x, y = projection.project(lon, lat)
        assert geo.is_land(land_mask, x, y), key


def test_archipelagos_not_on_mainland_mask(map_geo, land_mask, projection):
    for arch in map_geo["archipelagos"]:
        for isl in arch["islands"]:
            x, y = projection.project(*isl["lonlat"])
            assert not geo.is_land(land_mask, x, y), isl["name"]
            assert geo.nearest_land(land_mask, x, y, 6) is None, isl["name"]


def test_sea_and_inland_points(land_mask, projection):
    assert geo.is_land(land_mask, *projection.project(105.84, 21.03))   # Hà Nội
    assert not geo.is_land(land_mask, *projection.project(111.0, 13.5))  # Biển Đông


def test_nearest_land_on_land_returns_point(land_mask, projection):
    x, y = projection.project(105.84, 21.03)
    assert geo.nearest_land(land_mask, x, y) == (x, y)


def test_nearest_land_snaps_from_sea():
    mask = geo.GridMask.from_rows([[0, 0, 0, 0], [0, 0, 0, 1], [0, 0, 0, 0]])
    assert geo.nearest_land(mask, 8, 24, 1) is None
    assert geo.nearest_land(mask, 8, 24, 3) == geo.cell_center(3, 1)


def _start_pos(chapter, mask, proj):
    loc = unlocks.first_available(chapter, [])
    nx, ny = geo.node_world_pos(loc, proj)
    snapped = geo.nearest_land(mask, nx, ny + 40, 6)
    if snapped is None:
        snapped = geo.nearest_land(mask, nx, ny, 6)
    return snapped


def test_nodes_reachable(content, land_mask, projection):
    """M2: from each chapter's start, A* reaches nearest_land(node) and ends within 56 px of the node."""
    for chapter in content.chapters:
        start = _start_pos(chapter, land_mask, projection)
        assert start is not None, chapter.id
        for loc in chapter.locations:
            node = geo.node_world_pos(loc, projection)
            target = geo.nearest_land(land_mask, node[0], node[1], 6)
            assert target is not None, loc.id
            path = pathfinding.find_path(land_mask, start, target)
            assert path is not None, loc.id
            end = path[-1]
            assert math.hypot(end[0] - node[0], end[1] - node[1]) <= INTERACT_RADIUS, loc.id
