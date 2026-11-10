"""Code-drawn map sprites (ui/sprites.py): every NPC and the player render in all directions and frames, the
cache, facing from movement vectors, and consistency with the dialogue portraits (ui/npc_portrait.py)."""

import pygame
import pytest

from ui import npc_portrait, sprites


@pytest.fixture(scope="module", autouse=True)
def _display():
    pygame.init()
    if pygame.display.get_surface() is None:
        pygame.display.set_mode((64, 64))
    yield


@pytest.fixture(autouse=True)
def fresh_cache():
    sprites.clear_cache()
    sprites.last_error = None
    yield
    sprites.clear_cache()


def all_npcs(content):
    return [loc.npc for ch in content.chapters for loc in ch.locations]


def pixels(surf):
    return pygame.image.tobytes(surf, "RGBA")


def test_choices_are_the_portrait_choices():
    assert sprites.CHOICES is npc_portrait.CHOICES


def test_every_choice_value_has_a_drawer():
    assert set(sprites.DRAWERS) == set(npc_portrait.CHOICES)
    for key, values in npc_portrait.CHOICES.items():
        assert set(sprites.DRAWERS[key]) == set(values), key


def test_player_look_uses_valid_choices():
    for key, value in sprites.PLAYER_LOOK.items():
        assert value in npc_portrait.CHOICES[key], key
    assert sprites.PLAYER_SKIN in npc_portrait.SKIN


def test_all_npcs_and_player_render_every_frame(content):
    npcs = all_npcs(content)
    assert len(npcs) == 17
    keys = [sprites.PLAYER_KEY] + [sprites.npc_key(n) for n in npcs]
    for key in keys:
        for d in sprites.DIRECTIONS:
            for pose, count in (("walk", sprites.WALK_FRAMES), ("idle", sprites.IDLE_FRAMES)):
                for i in range(count):
                    surf = sprites.frame(key, d, pose, i)
                    assert surf.get_size() == (sprites.FRAME_W, sprites.FRAME_H)
                    box = surf.get_bounding_rect()
                    assert box.w * box.h > 300, (key, d, pose, i)
                    assert sprites.last_error is None, sprites.last_error
        sil = sprites.silhouette(key)
        assert sil.get_size() == (sprites.FRAME_W, sprites.FRAME_H)
        assert sil.get_bounding_rect().w > 10
        assert sprites.last_error is None


def test_walk_and_idle_frames_differ():
    key = sprites.PLAYER_KEY
    for d in sprites.DIRECTIONS:
        walk = {pixels(sprites.frame(key, d, "walk", i)) for i in range(sprites.WALK_FRAMES)}
        idle = {pixels(sprites.frame(key, d, "idle", i)) for i in range(sprites.IDLE_FRAMES)}
        assert len(walk) >= 3 and len(idle) >= 2, d


def test_npc_sprites_are_distinct(content):
    images = [pixels(sprites.frame(sprites.npc_key(n), "down", "idle", 0)) for n in all_npcs(content)]
    assert len(set(images)) == len(images)
    assert pixels(sprites.frame(sprites.PLAYER_KEY, "down", "idle", 0)) not in images


def test_right_is_left_mirrored():
    left = sprites.frame(sprites.PLAYER_KEY, "left", "walk", 1)
    right = sprites.frame(sprites.PLAYER_KEY, "right", "walk", 1)
    assert pixels(pygame.transform.flip(left, True, False)) == pixels(right)


def test_npc_key_and_palette_match_the_portrait(content):
    for npc in all_npcs(content):
        look, skin = npc_portrait.look_and_skin(npc.name, npc.title, npc.appearance)
        assert look == npc_portrait.resolve(npc.name, npc.title, npc.appearance)
        key = sprites.npc_key(npc)
        assert dict(key[0]) == look and key[1] == skin
        pal = sprites.palette(key)
        assert pal["skin"] == skin
        assert pal["cloth"] == npc_portrait.CLOTH[look["outfit_color"]]
        assert pal["hair"] == npc_portrait.HAIR[look["hair"]]
        assert pal["head_cloth"] == npc_portrait.HEAD_CLOTH[look["outfit_color"]]
        assert pal["leather"] == npc_portrait._mix(pal["cloth"], npc_portrait.LEATHER, 0.65)
    assert sprites.palette(sprites.PLAYER_KEY)["head_cloth"] == npc_portrait.HEAD_CLOTH["do_tram"]


def test_cache():
    a = sprites.frame(sprites.PLAYER_KEY, "down", "idle", 0)
    assert sprites.frame(sprites.PLAYER_KEY, "down", "idle", 0) is a
    big = sprites.frame(sprites.PLAYER_KEY, "down", "idle", 0, 2.0)
    assert big is not a and big.get_size() == (2 * sprites.FRAME_W, 2 * sprites.FRAME_H)
    assert sprites.silhouette(sprites.PLAYER_KEY) is sprites.silhouette(sprites.PLAYER_KEY)
    assert sprites.shadow() is sprites.shadow()
    sprites.clear_cache()
    assert not sprites._CACHE
    assert sprites.frame(sprites.PLAYER_KEY, "down", "idle", 0) is not a
    for i in range(sprites._CACHE_MAX + 20):
        sprites.shadow(1.0 + i / 1000.0)
        assert len(sprites._CACHE) <= sprites._CACHE_MAX


@pytest.mark.parametrize("args,expected", [
    ((1, 0), "right"), ((-1, 0), "left"), ((0, 1), "down"), ((0, -1), "up"),
    ((0, 0, "left"), "left"), ((0, 0), "down"),
    ((1, 1, None), "down"), ((1, 1, "right"), "right"), ((1, 1, "down"), "down"),
    ((0.2, 1, "right"), "down"), ((1, 0.9, "up"), "down"), ((1, 0.5, "up"), "right"),
    ((-1, -1, "left"), "left"), ((-0.3, -1, "left"), "up"),
])
def test_facing_for(args, expected):
    assert sprites.facing_for(*args) == expected


def test_walk_and_idle_index():
    s = sprites.STRIDE_PX
    assert [sprites.walk_index(d) for d in (0, s - 0.01, s, 2 * s, 3 * s, 4 * s, 5 * s + 1)] == [0, 0, 1, 2, 3, 0, 1]
    p = sprites.IDLE_PERIOD
    assert [sprites.idle_index(t) for t in (0, p / 4 - 1e-6, p / 4, p / 2, 3 * p / 4, p - 1e-9, p)] == \
        [0, 0, 1, 2, 3, 3, 0]
    assert sprites.idle_index(0.0, 2.0, 1.0) == 2


def test_render_failure_falls_back(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("draw failed")

    monkeypatch.setattr(sprites, "_render", boom)
    surf = sprites.frame(sprites.PLAYER_KEY, "down", "walk", 0)
    assert isinstance(surf, pygame.Surface) and surf.get_size() == (sprites.FRAME_W, sprites.FRAME_H)
    assert isinstance(sprites.last_error, RuntimeError)
    assert isinstance(sprites.frame(sprites.PLAYER_KEY, "right", "walk", 0), pygame.Surface)
    assert isinstance(sprites.frame(sprites.PLAYER_KEY, "sideways", "walk", 0), pygame.Surface)
