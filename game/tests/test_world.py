"""World layer: player movement on the land mask, node positions (M2), map rendering at the configured K."""

import pygame
import pytest

from logic.geo import GridMask, is_land, nearest_land, node_world_pos
from world.camera import Camera
from world.map_renderer import MINIMAP_SIZE, MapRenderer, get_world
from world.nodes import INTERACT_RADIUS, NodeLayer
from world.player import FRAME_H, FRAME_W, Player, frames

CH1 = "ch1_bach_dang_938"


@pytest.fixture(scope="module", autouse=True)
def _pygame():
    pygame.init()
    yield


def _coast_point(projection, land_mask, lon, lat):
    x, y = projection.project(lon, lat)
    p = nearest_land(land_mask, x, y, 6)
    assert p is not None
    return p


def test_player_cannot_enter_sea(projection, land_mask):
    # Đà Nẵng: the sea is due east
    start = _coast_point(projection, land_mask, 108.22, 16.07)
    player = Player(start, land_mask)
    xs = []
    for _ in range(240):
        player.update(1 / 60.0, (1, 0))
        assert is_land(land_mask, player.x, player.y)
        xs.append(player.x)
    assert max(xs) - start[0] < 120  # stopped at the coast instead of walking out to sea


def test_player_slides_along_coast():
    # straight north-south coast: land in columns 0-9, sea from column 10 (x >= 160 px)
    mask = GridMask.from_rows([[1] * 10 + [0] * 10 for _ in range(40)])
    player = Player((150.0, 500.0), mask)
    for _ in range(120):
        player.update(1 / 60.0, (1, -1))  # push north-east into the sea
        assert is_land(mask, player.x, player.y) and player.x < 160
    assert player.y < 500 - 200  # the blocked x axis is rejected, the y axis still moves (sliding)


def test_player_slides_on_real_coast(projection, land_mask):
    start = _coast_point(projection, land_mask, 108.22, 16.07)
    player = Player(start, land_mask)
    moved = 0.0
    for _ in range(180):
        before = player.pos
        player.update(1 / 60.0, (1, 1))
        assert is_land(land_mask, player.x, player.y)
        moved += abs(player.x - before[0]) + abs(player.y - before[1])
    assert moved > 40


def test_player_follows_path_and_animates(projection, land_mask):
    from logic.pathfinding import find_path

    a = _coast_point(projection, land_mask, 105.85, 21.03)   # Hà Nội
    b = _coast_point(projection, land_mask, 106.30, 20.95)
    steps = []
    player = Player(a, land_mask, on_step=lambda: steps.append(1))
    player.set_path(find_path(land_mask, a, b))
    for _ in range(600):
        player.update(1 / 60.0)
        if not player.path:
            break
    assert not player.path
    assert abs(player.x - b[0]) < 2 and abs(player.y - b[1]) < 2
    assert steps  # footstep every 2nd walk frame
    sprites = frames()
    assert set(sprites) == {"down", "left", "right", "up"}
    assert all(len(v) == 4 and v[0].get_size() == (FRAME_W, FRAME_H) for v in sprites.values())


def test_node_positions_include_map_offset(content, projection):
    chapter = content.chapter(CH1)
    layer = NodeLayer(chapter, projection)
    loc = chapter.location_by_id["l1_dai_la"]
    x, y = projection.project(loc.lon, loc.lat)
    assert loc.map_offset == (-30, 20)
    assert layer.by_id["l1_dai_la"].pos == (x - 30, y + 20)
    for node in layer.nodes:
        assert node.pos == node_world_pos(node.location, projection)
    assert layer.nearest(layer.by_id["l1_dai_la"].pos, INTERACT_RADIUS) is layer.by_id["l1_dai_la"]


def test_node_states(content, projection):
    chapter = content.chapter(CH1)
    layer = NodeLayer(chapter, projection)
    layer.set_states([])
    states = {n.id: n.state for n in layer.nodes}
    assert "available" in states.values() and "locked" in states.values()
    layer.set_states(chapter.location_ids)
    assert all(n.state == "completed" for n in layer.nodes)


def test_map_renders_at_configured_k(map_geo, projection):
    world = get_world(map_geo)
    assert world.proj.K == projection.K == float(map_geo["projection"]["K"])
    assert world.size == projection.world_size()
    assert world.minimap.get_size() == MINIMAP_SIZE
    sea = world.surface.get_at((world.size[0] - 10, world.size[1] // 2))[:3]
    land_px = _coast_point(projection, world.mask, 105.85, 21.03)
    land = world.surface.get_at((int(land_px[0]), int(land_px[1])))[:3]
    assert sea != land


def test_map_reduced_scale_fallback(map_geo, capsys):
    r = MapRenderer(map_geo, force_reduced=True)
    assert r.reduced and r.proj.K == 120.0
    assert r.size == r.proj.world_size()
    assert "[map] reduced scale" in capsys.readouterr().out


def test_camera_clamped():
    cam = Camera(1280, 720, 2560, 2768)
    cam.snap((0, 0))
    assert (cam.x, cam.y) == (0, 0)
    cam.snap((10000, 10000))
    assert (cam.x, cam.y) == (2560 - 1280, 2768 - 720)
    cam.update((1280, 1384), 1 / 60.0)
    assert 0 <= cam.x <= 1280 and 0 <= cam.y <= 2048
