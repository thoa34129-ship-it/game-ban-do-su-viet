import json
from pathlib import Path

import pygame

from core import assets, config
from core.audio import SoundManager


def test_font_files_present():
    for p in (config.FONT_REGULAR, config.FONT_BOLD, "assets/fonts/OFL.txt"):
        assert Path(p).is_file(), p
        assert Path(p).stat().st_size > 1000, p


def test_sfx_files_present_and_ogg_only():
    for name in config.SFX_NAMES:
        p = Path(config.SFX_DIR) / (name + ".ogg")
        assert p.is_file(), p
        assert p.read_bytes()[:4] == b"OggS", p
    assert Path(config.SFX_DIR, "LICENSE-CC0.txt").is_file()
    for p in Path("assets").rglob("*"):
        assert p.suffix.lower() not in (".wav", ".mp3"), p


def test_bundle_and_map_present():
    bundle = json.loads(Path(config.BUNDLE_PATH).read_text(encoding="utf-8"))
    assert bundle["schema_version"] == 1 and len(bundle["chapters"]) >= 1
    geo = json.loads(Path(config.MAP_PATH).read_text(encoding="utf-8"))
    assert "projection" in geo and "mainland" in geo


def test_render_vietnamese_text():
    pygame.font.init()
    assets.clear_cache()
    for weight in ("regular", "bold"):
        f = assets.font(22, weight)
        surf = f.render("Quần đảo Hoàng Sa (Việt Nam)", True, (255, 255, 255))
        assert surf.get_width() > 100 and surf.get_height() > 10
    assert assets.font(22) is assets.font(22)


def test_sound_manager_never_raises():
    sm = SoundManager()
    sm.play("click")
    sm.play("does_not_exist")
    sm.toggle_mute()
    sm.play("click")
    sm.set_volume(2.0)
    assert sm.volume == 1.0
