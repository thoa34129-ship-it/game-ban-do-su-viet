"""Procedural NPC portraits (ui/npc_portrait.py) and their use in the quest dialogue."""

import importlib.util
from pathlib import Path

import pygame
import pytest

from content import loader
from content.models import Npc
from ui import npc_portrait

LIMITS = Path(__file__).resolve().parents[2] / "backend" / "app" / "content" / "limits.py"
SIZE = npc_portrait.DESIGN


@pytest.fixture(autouse=True)
def fresh_cache():
    npc_portrait.clear_cache()
    yield
    npc_portrait.clear_cache()


def all_npcs(content):
    return [loc.npc for ch in content.chapters for loc in ch.locations]


def pixels(surf):
    return pygame.image.tobytes(surf, "RGBA")


def test_choices_match_backend_limits():
    spec = importlib.util.spec_from_file_location("content_limits", LIMITS)
    limits = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(limits)
    assert npc_portrait.CHOICES == limits.NPC_APPEARANCE


def test_every_npc_has_an_appearance_and_renders(content):
    npcs = all_npcs(content)
    assert len(npcs) == 17
    for npc in npcs:
        assert dict(npc.appearance), npc.name
        surf = npc_portrait.portrait(npc, SIZE)
        assert surf is not None, (npc.name, npc_portrait.last_error)
        assert surf.get_size() == SIZE


def test_portraits_are_deterministic_and_distinct(content):
    npcs = all_npcs(content)
    first = {npc.name: pixels(npc_portrait.portrait(npc, SIZE)) for npc in npcs}
    npc_portrait.clear_cache()
    again = {npc.name: pixels(npc_portrait.portrait(npc, SIZE)) for npc in npcs}
    assert first == again
    assert len(set(first.values())) == len(npcs)


def test_portrait_is_cached(content):
    npc = all_npcs(content)[0]
    assert npc_portrait.portrait(npc, SIZE) is npc_portrait.portrait(npc, SIZE)


@pytest.mark.parametrize("name, title, expected", [
    ("Bà Hàng Nước", "Người dân phường Thăng Long", {"gender": "female", "age": "old", "accessory": "am_tra"}),
    ("Ông Lão Chài", "Ngư dân vùng cửa biển", {"gender": "male", "age": "old", "headwear": "non_la",
                                               "accessory": "luoi"}),
    ("Thầy đồ Cổ Loa", "Người dạy chữ trong làng", {"headwear": "khan_dong", "outfit": "ao_dai"}),
    ("Chú Thương", "Lái đò sông Thương", {"accessory": "mai_cheo", "age": "adult"}),
    ("Anh Do Thám", "Lính trinh sát quân Trần", {"age": "young", "outfit": "ao_giap", "beard": "none"}),
    ("Cô Lúa", "Nông dân vùng Chương Mỹ", {"gender": "female", "outfit": "ao_tu_than", "accessory": "bo_lua"}),
    ("Ông Trùm", "Trưởng bản vùng biên", {"accessory": "tu_va"}),
    ("Cụ Đồ Nghè", "Nhà nho ở Đông Quan", {"hair": "bac", "beard": "dai", "accessory": "sach"}),
])
def test_missing_appearance_is_derived_from_name_and_title(name, title, expected):
    look = npc_portrait.resolve(name, title, None)
    assert set(look) == set(npc_portrait.CHOICES)
    for key, value in look.items():
        assert value in npc_portrait.CHOICES[key]
    for key, value in expected.items():
        assert look[key] == value, (key, look)
    assert npc_portrait.portrait(Npc(name, title), SIZE) is not None


def test_invalid_values_fall_back_to_derived():
    look = npc_portrait.resolve("Chị Mai", "Dân binh", {"headwear": "mu_bao_hiem", "colour": "x", "beard": "dai",
                                                       "accessory": "co"})
    assert look["headwear"] in npc_portrait.CHOICES["headwear"]
    assert look["beard"] == "none"  # never a beard on a female NPC
    assert look["accessory"] == "co"


def test_loader_keeps_bundles_without_appearance(bundle_dict):
    loc = dict(bundle_dict["chapters"][0]["locations"][0])
    loc["npc"] = {"name": "Cụ Lý", "title": "Người giữ cổng"}
    assert loader._location(loc).npc.appearance == ()
    loc["npc"] = {"name": "Cụ Lý", "title": "Người giữ cổng", "appearance": {"age": "old", "hair": "bac"}}
    assert loader._location(loc).npc.appearance == (("age", "old"), ("hair", "bac"))


def test_render_failure_returns_none(monkeypatch):
    def boom(*_args):
        raise RuntimeError("draw failed")

    monkeypatch.setattr(npc_portrait, "_render", boom)
    assert npc_portrait.portrait(Npc("Cụ Lý", "Người giữ cổng"), SIZE) is None
    assert isinstance(npc_portrait.last_error, RuntimeError)


def test_quest_dialogue_uses_portrait_or_initials(monkeypatch):
    from test_scene_smoke import CH1, make_app

    from scenes import quest

    pygame.init()
    screen = pygame.display.set_mode((1280, 720))
    app = make_app(screen)
    app.session.save.ensure_run(CH1)
    scene = quest.QuestScene(app, CH1, "l1_dai_la")
    calls = []
    real = quest.initials
    monkeypatch.setattr(quest, "initials", lambda name: calls.append(name) or real(name))

    scene._draw_dialogue(screen)
    assert calls == []  # drawn portrait, no initials
    assert screen.get_at(quest.NPC_ART.center)[:3] != pygame.Color(*quest.theme.PANEL)[:3]

    npc_portrait.clear_cache()
    monkeypatch.setattr(npc_portrait, "_render", lambda *a: 1 / 0)
    scene._draw_dialogue(screen)
    assert calls == ["Cụ Lý"]  # failure -> initials placeholder, no crash
