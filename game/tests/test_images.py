"""Commons images: manifest copy, files, size budget, safe loading/fallback, contrast and quest rendering."""

import json
import os
from pathlib import Path

import pygame
import pytest

from core import config
from core import images as img_mod
from core.images import (
    ImageLibrary,
    credit_lines,
    event_visual,
    featured_character,
    is_unclear,
    parse_manifest,
    unclear_credit_lines,
)
from scenes.quest import DOCUMENTS, EVENTS, QuestScene
from scenes.settings import credits_text
from test_scene_smoke import make_app, run_frames
from ui import theme

GAME_DIR = Path(__file__).resolve().parent.parent
REPO = GAME_DIR.parent
PACKED = GAME_DIR / "assets" / "data" / "images.json"
SOURCE = REPO / "data" / "images.json"
IMG_ROOT = GAME_DIR / "assets" / "img"

# Mirrors backend/app/content/limits.py (game tests must not import the backend).
IMAGE_MAX_PX = {"portraits": (256, 256), "documents": (640, 640), "backgrounds": (1280, 720)}
IMAGE_BUDGET_BYTES = 3 * 1024 * 1024


def manifest():
    return json.loads(PACKED.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def screen():
    pygame.init()
    return pygame.display.set_mode((1280, 720))


@pytest.fixture()
def app(screen):
    img_mod.clear_cache()
    return make_app(screen)


def write_manifest(tmp_path, entries):
    path = tmp_path / "images.json"
    path.write_text(json.dumps({"schema_version": 1, "images": entries}), encoding="utf-8")
    return path


def entry(iid, file, subjects=None):
    return {"id": iid, "file": file, "title": "T " + iid, "author": "A", "license": "CC0",
            "subjects": subjects or [{"kind": "character", "id": "tran_hung_dao", "role": "portrait",
                                      "doc_index": None}]}


# --------------------------------------------------------------------------- shipped files


def test_packed_manifest_is_a_copy_of_data():
    assert PACKED.read_bytes() == SOURCE.read_bytes()


def test_every_file_exists_loads_and_fits(screen):
    total = 0
    for rec in manifest()["images"]:
        path = IMG_ROOT / rec["file"]
        assert path.is_file(), path
        total += path.stat().st_size
        surf = pygame.image.load(str(path))
        mw, mh = IMAGE_MAX_PX[rec["file"].split("/")[0]]
        assert surf.get_width() <= mw and surf.get_height() <= mh, rec["file"]
    assert total <= IMAGE_BUDGET_BYTES


def test_no_webp_assets():
    assert not [p for p in (GAME_DIR / "assets").rglob("*") if p.suffix.lower() == ".webp"]


# --------------------------------------------------------------------------- library


def test_missing_manifest_gives_empty_library(tmp_path):
    lib = ImageLibrary(str(tmp_path / "nope.json"), str(tmp_path))
    assert lib.records == {} and lib.get("character", "tran_hung_dao", "portrait") is None
    assert lib.background("l1_bach_dang") is None


def test_missing_file_returns_none(screen, tmp_path):
    path = write_manifest(tmp_path, [entry("img_x", "portraits/missing.jpg")])
    lib = ImageLibrary(str(path), str(tmp_path))
    rec = lib.get("character", "tran_hung_dao", "portrait")
    assert rec is not None
    assert lib.surface(rec, (50, 60), "cover") is None
    assert lib.surface(rec, (50, 60), "cover") is None  # negative cache, still no exception


def test_corrupt_file_returns_none(screen, tmp_path):
    (tmp_path / "portraits").mkdir()
    (tmp_path / "portraits" / "bad.jpg").write_bytes(os.urandom(2048))
    path = write_manifest(tmp_path, [entry("img_bad", "portraits/bad.jpg")])
    lib = ImageLibrary(str(path), str(tmp_path))
    assert lib.surface(lib.records["img_bad"], (50, 60)) is None


def test_cache_returns_same_surface(screen, tmp_path):
    (tmp_path / "portraits").mkdir()
    pygame.image.save(pygame.Surface((40, 80)), str(tmp_path / "portraits" / "ok.png"))
    path = write_manifest(tmp_path, [entry("img_ok", "portraits/ok.png")])
    lib = ImageLibrary(str(path), str(tmp_path))
    rec = lib.records["img_ok"]
    a = lib.surface(rec, (30, 30), "cover")
    assert a is not None and a.get_size() == (30, 30)
    assert lib.surface(rec, (30, 30), "cover") is a
    contain = lib.surface(rec, (30, 30), "contain")
    assert contain.get_size() == (15, 30)


def test_parse_manifest_skips_bad_entries():
    lib = parse_manifest({"images": [None, {"id": 1}, entry("img_a", "portraits/a.jpg")]})
    assert list(lib["records"]) == ["img_a"]


def test_featured_character_and_event_visual(content):
    lib = ImageLibrary()
    seen = 0
    for chapter in content.chapters:
        for loc in chapter.locations:
            found = featured_character(chapter, loc, lib)
            if found is not None:
                seen += 1
                assert lib.get("character", found[0], "portrait") is found[1]
        for ev in chapter.events:
            vis = event_visual(ev, lib)
            if vis is not None:
                assert vis[1] in ("thumb", "portrait")
    assert seen >= 1


def test_background_overlay_contrast():
    r, g, b, a = theme.BG_IMAGE_OVERLAY
    k = a / 255.0
    blended = tuple(round(c * k + 255 * (1 - k)) for c in (r, g, b))  # worst case: white photo pixel
    for fg in (theme.TEXT, theme.TEXT_MUTED, theme.ACCENT):
        assert theme.contrast(fg, blended) >= 4.5, (fg, blended, theme.contrast(fg, blended))


# --------------------------------------------------------------------------- scenes


def _pairs(content):
    return [(c.id, loc.id) for c in content.chapters for loc in c.locations]


def test_quest_renders_every_location_with_images(app):
    lib = app.images
    for cid, lid in _pairs(app.session.content):
        app.session.save.ensure_run(cid)
        app.chapter_id = cid
        quest = QuestScene(app, cid, lid)
        app.scenes.push(quest)
        run_frames(app, 3)
        quest._goto(DOCUMENTS)
        run_frames(app, 3)
        expected = lib.get("location", lid, "document", quest.doc) is not None
        assert (quest._doc_layout()[1] is not None) == expected, lid
        quest._goto(EVENTS)
        run_frames(app, 3)
        app.scenes.pop()
        run_frames(app, 1)


def test_doc_layout_with_and_without_image(app):
    app.session.save.ensure_run("ch2_nguyen_mong_3")
    with_img = QuestScene(app, "ch2_nguyen_mong_3", "l2_bach_dang")
    with_img._goto(DOCUMENTS)
    body, image = with_img._doc_layout()
    assert image is not None and body.right < image.x
    without = QuestScene(app, "ch2_nguyen_mong_3", "l2_lang_son")
    without._goto(DOCUMENTS)
    body, image = without._doc_layout()
    assert image is None and body.w == 980


def test_credits_list_every_image(app):
    credits = credits_text(app)
    for rec in manifest()["images"]:
        if is_unclear(rec):
            assert rec["title"] in credits and rec["site_name"] in credits
        else:
            assert rec["title"] in credits and rec["license"] in credits
    assert credit_lines(app.images)
    assert config.IMAGES_PATH.endswith("images.json")


# --------------------------------------------------------------------------- unclear-license images


def unclear_entry(iid="img_duong_dinh_nghe", file="portraits/duong_dinh_nghe.jpg", cid="duong_dinh_nghe"):
    return {"id": iid, "file": file, "title": "Tượng " + iid, "author": "Không rõ", "license": "unknown",
            "license_status": "unclear", "site_name": "Báo Ví Dụ",
            "source_page_url": "https://bao.example.vn/bai-viet/123",
            "subjects": [{"kind": "character", "id": cid, "role": "portrait", "doc_index": None}]}


def test_parse_manifest_can_drop_unclear_entries():
    data = {"images": [entry("img_a", "portraits/a.jpg"), unclear_entry()]}
    full = parse_manifest(data)
    assert set(full["records"]) == {"img_a", "img_duong_dinh_nghe"}
    hidden = parse_manifest(data, include_unclear=False)
    assert list(hidden["records"]) == ["img_a"]
    assert ("character", "duong_dinh_nghe", "portrait", None) not in hidden["index"]


def test_hidden_unclear_library_falls_back(tmp_path):
    path = write_manifest(tmp_path, [unclear_entry()])
    assert ImageLibrary(str(path), str(tmp_path), include_unclear=False).get(
        "character", "duong_dinh_nghe", "portrait") is None
    assert ImageLibrary(str(path), str(tmp_path), include_unclear=True).get(
        "character", "duong_dinh_nghe", "portrait") is not None


def test_credits_text_lists_unclear_images(app, tmp_path):
    path = write_manifest(tmp_path, [entry("img_a", "portraits/a.jpg"), unclear_entry()])
    img_mod._LIBRARY = ImageLibrary(str(path), str(tmp_path), include_unclear=True)
    try:
        credits = credits_text(app)
        assert "Ảnh chưa rõ giấy phép" in credits
        assert "bao.example.vn" in credits and "Báo Ví Dụ" in credits
        assert "T img_a" in credits.split("Ảnh chưa rõ giấy phép")[0]  # free image stays in the Commons line
        assert unclear_credit_lines(app.images) == [
            "Tượng img_duong_dinh_nghe – Báo Ví Dụ, Không rõ (nguồn: bao.example.vn)"]
        assert all("Tượng" not in line for line in credit_lines(app.images))
    finally:
        img_mod.clear_cache()
