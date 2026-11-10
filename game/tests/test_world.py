"""World layer: player movement on the land mask, node positions (M2), map rendering at the configured K."""

import pygame
import pytest

from logic.geo import GridMask, is_land, nearest_land, node_world_pos
from world.camera import Camera
from world.map_renderer import MINIMAP_SIZE, MapRenderer, get_world
from world.nodes import DRAW_RADIUS, INTERACT_RADIUS, NodeLayer
from world.player import FRAME_H, FRAME_W, Player, frames

CH1 = "ch1_bach_dang_938"
CHAPTERS = ("ch1_bach_dang_938", "ch2_nguyen_mong_3", "ch3_lam_son")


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


# ---------------------------------------------------------------- player animation / facing (ui/sprites.py)


def _open_mask(cols=60, rows=40):
    return GridMask.from_rows([[1] * cols for _ in range(rows)])


def test_player_keyboard_facing():
    player = Player((300.0, 300.0), _open_mask())
    player.update(1 / 60.0, (1, 0))
    assert player.direction == "right" and player.moving
    player.update(1 / 60.0, (0, -1))
    assert player.direction == "up"
    player.update(1 / 60.0, (1, 0))
    player.update(1 / 60.0, (1, 1))
    assert player.direction == "right"  # diagonal keeps the current axis (hysteresis)
    player.update(1 / 60.0, (-1, 0))
    assert player.direction == "left"


def test_player_path_faces_movement_and_stops(land_mask, projection):
    from logic.pathfinding import find_path

    a = _coast_point(projection, land_mask, 105.85, 21.03)   # Hà Nội
    b = (a[0] + 200, a[1])
    if not is_land(land_mask, *b):
        b = _coast_point(projection, land_mask, 106.30, 20.95)
    player = Player(a, land_mask)
    player.set_path(find_path(land_mask, a, b))
    seen = set()
    for _ in range(600):
        player.update(1 / 60.0)
        if player.moving:
            seen.add(player.direction)
        if not player.path:
            break
    assert "right" in seen
    player.update(1 / 60.0)
    assert not player.moving and player.frame == 0


def test_player_pushing_into_sea_turns_without_moving(projection, land_mask):
    start = _coast_point(projection, land_mask, 108.22, 16.07)   # Đà Nẵng, sea due east
    player = Player(start, land_mask)
    for _ in range(240):
        player.update(1 / 60.0, (1, 0))
    player.direction = "up"
    before = player.pos
    player.update(1 / 60.0, (1, 0))
    assert player.pos == before and not player.moving
    assert player.direction == "right"


def test_player_walk_frame_follows_distance_not_frame_rate():
    a = Player((100.0, 300.0), _open_mask())
    b = Player((100.0, 300.0), _open_mask())
    for _ in range(50):
        a.update(1 / 60.0, (1, 0))
    for _ in range(25):
        b.update(1 / 30.0, (1, 0))
    assert abs(a.walk_dist - b.walk_dist) < 1e-6
    assert a.frame == b.frame


def test_player_idle_advances_only_when_stopped():
    player = Player((300.0, 300.0), _open_mask())
    player.update(0.5)
    assert player.idle_t == pytest.approx(0.5) and not player.moving
    player.update(1 / 60.0, (1, 0))
    assert player.idle_t == 0.0 and player.moving
    player.update(0.25)
    player.update(0.25)
    assert player.idle_t == pytest.approx(0.5)


def test_player_footsteps_every_60px():
    steps = []
    player = Player((100.0, 300.0), _open_mask(), on_step=lambda: steps.append(1))
    while player.walk_dist < 330:
        player.update(1 / 60.0, (1, 0))
    assert len(steps) == 5


def test_player_face_towards():
    player = Player((100.0, 100.0), _open_mask())
    player.face_towards((140.0, 110.0))
    assert player.direction == "right"
    player.face_towards((100.0, 40.0))
    assert player.direction == "up"


# ---------------------------------------------------------------- NPCs on the map (world/npcs.py)


def _npc_layer(content, projection, land_mask, cid):
    from world.npcs import NpcLayer

    nodes = NodeLayer(content.chapter(cid), projection)
    return nodes, NpcLayer(nodes, land_mask)


@pytest.mark.parametrize("cid", CHAPTERS)
def test_npcs_do_not_cover_markers_or_each_other(content, projection, land_mask, cid):
    nodes, npcs = _npc_layer(content, projection, land_mask, cid)
    assert [s.node for s in npcs.spots] == nodes.nodes
    markers = [pygame.Rect(int(n.pos[0] - DRAW_RADIUS), int(n.pos[1] - DRAW_RADIUS), 2 * DRAW_RADIUS, 2 * DRAW_RADIUS)
               for n in nodes.nodes]
    for i, s in enumerate(npcs.spots):
        assert not any(s.rect.colliderect(m) for m in markers), s.node.id
        assert not any(s.rect.colliderect(o.rect) for o in npcs.spots[i + 1:]), s.node.id
    _, again = _npc_layer(content, projection, land_mask, cid)
    assert [s.feet for s in again.spots] == [s.feet for s in npcs.spots]


def test_npc_hit_and_facing(content, projection, land_mask):
    nodes, npcs = _npc_layer(content, projection, land_mask, CH1)
    first = npcs.spots[0]
    assert npcs.hit(first.rect.center) is first.node
    assert npcs.hit((-1000, -1000)) is None
    fx, fy = npcs.spot(first.node.id)
    npcs.update(1 / 60.0, (fx - 30, fy), first.node)
    assert first.facing == "left"
    assert all(s.facing == "down" for s in npcs.spots[1:])
    npcs.update(1 / 60.0, (fx - 30, fy), None)
    assert first.facing == "down"


def test_npc_draw_locked_uses_silhouette(content, projection, land_mask, monkeypatch):
    from ui import sprites

    nodes, npcs = _npc_layer(content, projection, land_mask, CH1)
    calls = []
    real = sprites.silhouette
    monkeypatch.setattr(sprites, "silhouette", lambda *a, **k: calls.append(a) or real(*a, **k))
    surf = pygame.Surface((1280, 720))
    cam = Camera(1280, 720, 4000, 4000)
    cam.snap(nodes.nodes[0].pos)
    for n in nodes.nodes:
        n.state = "locked"
    npcs.draw(surf, cam, 0.0)
    assert calls
    calls.clear()
    nodes.set_states(content.chapter(CH1).location_ids)
    npcs.draw(surf, cam, 1.0, split_y=nodes.nodes[0].pos[1], front=False)
    npcs.draw(surf, cam, 1.0, split_y=nodes.nodes[0].pos[1], front=True)
    assert not calls


# ---------------------------------------------------------------- name labels vs markers (U2)


@pytest.fixture(scope="module", params=["configured", "reduced"])
def scale(request, map_geo, projection):
    from logic.geo import Projection, build_land_mask
    from world.map_renderer import REDUCED_K

    proj = projection if request.param == "configured" else Projection(REDUCED_K, projection.lon0, projection.lat0)
    return proj, build_land_mask(map_geo, proj)


@pytest.mark.parametrize("cid", CHAPTERS)
def test_labels_never_cover_other_markers_or_labels(content, scale, cid):
    from world.nodes import marker_rect
    from world.npcs import NpcLayer

    proj, mask = scale
    nodes = NodeLayer(content.chapter(cid), proj)
    for layer in (nodes, NpcLayer(nodes, mask).layer):   # before and after the labels move off the NPC sprites
        labels = {n.id: layer.label_rect(n) for n in layer.nodes}
        for n in layer.nodes:
            for m in layer.nodes:
                if m is not n:
                    assert not labels[n.id].colliderect(marker_rect(m.pos)), (proj.K, n.id, m.id)
                    assert not labels[n.id].colliderect(labels[m.id]), (proj.K, n.id, m.id)


@pytest.mark.parametrize("cid", CHAPTERS)
def test_npcs_clear_of_markers_and_other_labels_at_both_scales(content, scale, cid):
    from world.npcs import NpcLayer

    proj, mask = scale
    nodes = NodeLayer(content.chapter(cid), proj)
    npcs = NpcLayer(nodes, mask)
    markers = [pygame.Rect(int(n.pos[0] - DRAW_RADIUS), int(n.pos[1] - DRAW_RADIUS), 2 * DRAW_RADIUS, 2 * DRAW_RADIUS)
               for n in nodes.nodes]
    for i, s in enumerate(npcs.spots):
        assert not any(s.rect.colliderect(m) for m in markers), (proj.K, s.node.id)
        assert not any(s.rect.colliderect(o.rect) for o in npcs.spots[i + 1:]), (proj.K, s.node.id)
        for n in nodes.nodes:
            if n is not s.node:
                assert not s.rect.colliderect(nodes.label_rect(n)), (proj.K, s.node.id, n.id)
