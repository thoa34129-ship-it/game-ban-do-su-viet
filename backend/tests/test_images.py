"""Image manifest (data/images.json): schema, validator rules, CLI, credits, /about and the og/twitter meta."""

from __future__ import annotations

import copy
import html
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from app.content import limits
from app.content.images import credits, load_manifest, split_credits
from app.content.validation import load_images_file, schema_issues, validate_files, validate_images

REPO = Path(__file__).resolve().parents[2]
DATA_DIR = REPO / "data"
IMG_DIR = REPO / "game" / "assets" / "img"

BASE = {
    "schema_version": 1,
    "images": [
        {
            "id": "img_tran_hung_dao",
            "file": "portraits/tran_hung_dao.jpg",
            "commons_title": "File:Painting of Tran Hung Dao.jpg",
            "commons_page_url": "https://commons.wikimedia.org/wiki/File:Painting_of_Tran_Hung_Dao.jpg",
            "original_url": "https://upload.wikimedia.org/wikipedia/commons/a/ab/Painting_of_Tran_Hung_Dao.jpg",
            "title": "Tranh chân dung Trần Hưng Đạo",
            "author": "Không rõ tác giả",
            "license": "Public domain",
            "license_url": None,
            "modifications": "Thu nhỏ, lưu JPEG.",
            "crop": None,
            "subjects": [{"kind": "character", "id": "tran_hung_dao", "role": "portrait", "doc_index": None}],
        },
        {
            "id": "img_bach_dang_1288",
            "file": "documents/coc_bach_dang_1288.jpg",
            "commons_title": "File:Stakes 1288.jpg",
            "commons_page_url": "https://commons.wikimedia.org/wiki/File:Stakes_1288.jpg",
            "original_url": "https://upload.wikimedia.org/wikipedia/commons/c/cd/Stakes_1288.jpg",
            "title": "Cọc Bạch Đằng 1288",
            "author": "Người chụp",
            "license": "CC BY-SA 3.0",
            "license_url": "https://creativecommons.org/licenses/by-sa/3.0",
            "modifications": "Thu nhỏ, lưu JPEG.",
            "crop": [0.1, 0.0, 0.9, 1.0],
            "subjects": [
                {"kind": "location", "id": "l2_bach_dang", "role": "document", "doc_index": 0},
                {"kind": "event", "id": "ev_1288_tran_bach_dang", "role": "thumbnail", "doc_index": None},
            ],
        },
    ],
}


UNCLEAR = {
    "id": "img_duong_dinh_nghe",
    "file": "portraits/duong_dinh_nghe.jpg",
    "source_page_url": "https://example.gov.vn/bai-viet/den-tho-duong-dinh-nghe",
    "original_url": "https://example.gov.vn/media/duong_dinh_nghe.jpg",
    "site_name": "Cổng thông tin ví dụ",
    "title": "Tượng Dương Đình Nghệ tại đền thờ (ví dụ)",
    "author": "Không rõ",
    "license": limits.IMAGE_UNKNOWN_LICENSE,
    "license_status": limits.IMAGE_LICENSE_STATUS_UNCLEAR,
    "license_url": None,
    "note": limits.IMAGE_UNCLEAR_NOTE,
    "retrieved": "2026-10-13",
    "modifications": "Cắt khung chân dung tỉ lệ 4:5, thu nhỏ còn 192×240 px, lưu JPEG (chất lượng 80).",
    "crop": [0.2, 0.05, 0.8, 0.6],
    "subjects": [{"kind": "character", "id": "duong_dinh_nghe", "role": "portrait", "doc_index": None}],
}


@pytest.fixture(scope="module")
def shipped():
    files = validate_files(DATA_DIR)
    assert not files.has_errors, files.issues
    return files


@pytest.fixture()
def doc():
    return copy.deepcopy(BASE)


@pytest.fixture()
def assets(tmp_path):
    for img in BASE["images"] + [UNCLEAR]:
        path = tmp_path / img["file"]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"\xff\xd8\xff" + b"0" * 100)
    return tmp_path


def run(doc, shipped, assets_dir=None):
    return validate_images(doc, shipped.characters, shipped.chapters, assets_dir)


def codes(issues, level="error"):
    return {i.message.split(":", 1)[0] for i in issues if i.level == level}


# --------------------------------------------------------------------------- schema + rules


def test_valid_manifest_has_no_issues(doc, shipped, assets):
    assert schema_issues(doc, "imagesFile", "images.json") == []
    assert run(doc, shipped, assets) == []


def test_schema_rejects_non_free_license_and_bad_file(doc):
    doc["images"][0]["license"] = "CC BY-NC 4.0"
    doc["images"][1]["file"] = "documents/Bad Name.webp"
    issues = schema_issues(doc, "imagesFile", "images.json")
    paths = {i.path for i in issues}
    assert "images.json#/images/0/license" in paths and "images.json#/images/1/file" in paths


def test_license_rules(doc, shipped):
    doc["images"][0]["license"] = "CC BY-NC 4.0"
    assert "E-IMAGE-LICENSE" in codes(run(doc, shipped))
    doc = copy.deepcopy(BASE)
    doc["images"][1]["license_url"] = None  # CC BY-SA without license_url
    assert "E-IMAGE-LICENSE" in codes(run(doc, shipped))
    doc["images"][1]["license_url"] = "https://example.org/license"
    assert "E-IMAGE-LICENSE" in codes(run(doc, shipped))


def test_duplicate_id_and_file(doc, shipped):
    doc["images"][1]["id"] = "img_tran_hung_dao"
    doc["images"][1]["file"] = "portraits/tran_hung_dao.jpg"
    issues = [i for i in run(doc, shipped) if i.message.startswith("E-ID-UNIQUE")]
    assert len(issues) == 2


@pytest.mark.parametrize(
    "mutate",
    [
        lambda d: d["images"][0]["subjects"][0].update(id="nobody"),
        lambda d: d["images"][1]["subjects"][0].update(id="l9_nowhere"),
        lambda d: d["images"][1]["subjects"][1].update(id="ev_nothing"),
        lambda d: d["images"][0]["subjects"][0].update(role="background"),
        lambda d: d["images"][1]["subjects"][0].update(doc_index=1),  # l2_bach_dang has 1 document
        lambda d: d["images"][1]["subjects"][0].update(doc_index=None),
        lambda d: d["images"][1]["subjects"][1].update(doc_index=0),
        lambda d: d["images"][0].update(file="documents/tran_hung_dao.jpg"),  # portrait outside portraits/
    ],
)
def test_reference_rules(doc, shipped, mutate):
    mutate(doc)
    assert "E-IMAGE-REF" in codes(run(doc, shipped))


def test_same_subject_claimed_twice(doc, shipped):
    extra = copy.deepcopy(doc["images"][0])
    extra.update(id="img_other", file="portraits/other.jpg")
    doc["images"].append(extra)
    assert "E-IMAGE-DUP" in codes(run(doc, shipped))


def test_text_limits_and_nfc(doc, shipped):
    doc["images"][0]["title"] = "x" * (limits.IMAGE_TEXT["image.title"][1] + 1)
    doc["images"][1]["author"] = "Tra\u0300n"  # decomposed (not NFC)
    found = codes(run(doc, shipped))
    assert {"E-LIMITS", "E-NFC"} <= found


def test_missing_file(doc, shipped, assets):
    (assets / "portraits" / "tran_hung_dao.jpg").unlink()
    issues = run(doc, shipped, assets)
    assert any(i.message.startswith("E-IMAGE-FILE") and i.path == "images/img_tran_hung_dao/file" for i in issues)


def test_budget(doc, shipped, assets):
    (assets / "documents" / "coc_bach_dang_1288.jpg").write_bytes(b"0" * int(3.1 * 1024 * 1024))
    issues = run(doc, shipped, assets)
    assert "E-IMAGE-BUDGET" in codes(issues)
    assert "W-IMAGE-SIZE" in codes(issues, "warning")


def test_budget_warning(doc, shipped, assets):
    (assets / "documents" / "coc_bach_dang_1288.jpg").write_bytes(b"0" * int(2.2 * 1024 * 1024))
    issues = run(doc, shipped, assets)
    assert "E-IMAGE-BUDGET" not in codes(issues)
    assert "W-IMAGE-BUDGET" in codes(issues, "warning")


# --------------------------------------------------------------------------- unclear-license entries


def test_unclear_entry_is_a_warning_not_an_error(doc, shipped, assets):
    doc["images"].append(copy.deepcopy(UNCLEAR))
    assert schema_issues(doc, "imagesFile", "images.json") == []
    issues = run(doc, shipped, assets)
    assert [i for i in issues if i.level == "error"] == []
    warned = [i for i in issues if i.message.startswith("W-UNLICENSED-IMAGE")]
    assert len(warned) == 1 and warned[0].path == "images/img_duong_dinh_nghe/license"


@pytest.mark.parametrize(
    "mutate",
    [
        lambda e: e.pop("source_page_url"),
        lambda e: e.update(note="Ảnh tự do"),
        lambda e: e.update(license_url="https://example.org/license"),
        lambda e: e.update(retrieved="13/10/2026"),
        lambda e: e.update(source_page_url="http://example.gov.vn/x"),
    ],
)
def test_schema_rejects_bad_unclear_entry(doc, mutate):
    entry = copy.deepcopy(UNCLEAR)
    mutate(entry)
    doc["images"].append(entry)
    paths = {i.path for i in schema_issues(doc, "imagesFile", "images.json")}
    assert any(p.startswith("images.json#/images/2") for p in paths), paths


def test_schema_rejects_license_status_on_free_entry(doc):
    doc["images"][0]["license_status"] = "unclear"
    paths = {i.path for i in schema_issues(doc, "imagesFile", "images.json")}
    assert "images.json#/images/0" in paths


def test_unclear_budget(doc, shipped, assets):
    doc["images"].append(copy.deepcopy(UNCLEAR))
    (assets / UNCLEAR["file"]).write_bytes(b"0" * (limits.IMAGE_UNCLEAR_BUDGET_BYTES + 1))
    issues = run(doc, shipped, assets)
    assert any(i.message.startswith("E-IMAGE-BUDGET") and i.path == "images/unclear" for i in issues)


def test_split_credits():
    free, unclear = split_credits(credits(BASE["images"] + [UNCLEAR]))
    assert [r["file"] for r in unclear] == [UNCLEAR["file"]]
    assert len(free) == 2 and all(r["license_status"] is None for r in free)


def test_about_shows_unclear_section(make_client, tmp_path):
    data = tmp_path / "about_data"
    shutil.copytree(DATA_DIR, data, ignore=shutil.ignore_patterns("*.py", "__pycache__"))
    (data / "images.json").write_text(
        json.dumps({"schema_version": 1, "images": BASE["images"] + [UNCLEAR]}, ensure_ascii=False), encoding="utf-8"
    )
    body = make_client(DATA_DIR=data).get("/about").text
    assert 'id="anh-chua-ro"' in body
    assert "Tác giả hoặc chủ sở hữu ảnh có thể liên hệ nhóm phát triển để gỡ ảnh." in body
    assert html.escape(UNCLEAR["source_page_url"]) in body and UNCLEAR["site_name"] in body
    assert "Chưa rõ giấy phép" in body


def test_about_hides_unclear_section_without_unclear_images(client):
    body = client.get("/about").text
    if not any(i.get("license_status") == "unclear" for i in load_manifest(DATA_DIR)):
        assert 'id="anh-chua-ro"' not in body


def test_missing_images_file_is_not_an_error(tmp_path):
    assert load_images_file(tmp_path) == (None, [])


def test_credits_order_and_tolerant_loader(tmp_path):
    rows = credits(BASE["images"])
    assert [r["file"] for r in rows] == ["documents/coc_bach_dang_1288.jpg", "portraits/tran_hung_dao.jpg"]
    assert set(rows[0]) == {
        "title", "author", "license", "license_url", "commons_page_url", "modifications", "file",
        "source_page_url", "site_name", "license_status", "note", "retrieved",
    }
    assert load_manifest(tmp_path) == []
    (tmp_path / "images.json").write_text("{broken", encoding="utf-8")
    assert load_manifest(tmp_path) == []


def test_shipped_manifest_is_valid_and_within_budget(shipped):
    doc, issues = load_images_file(DATA_DIR)
    assert doc is not None and issues == []
    found = validate_images(doc, shipped.characters, shipped.chapters, IMG_DIR)
    assert [i for i in found if i.level == "error"] == []
    assert "W-IMAGE-BUDGET" not in codes(found, "warning")
    total = sum((IMG_DIR / i["file"]).stat().st_size for i in doc["images"])
    assert total <= limits.IMAGE_BUDGET_BYTES


# --------------------------------------------------------------------------- CLI


def _cli(data_dir: Path, *extra):
    return subprocess.run(
        [sys.executable, str(DATA_DIR / "validate.py"), "--data-dir", str(data_dir), *extra],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


@pytest.fixture()
def data_copy(tmp_path):
    target = tmp_path / "data"
    shutil.copytree(DATA_DIR, target, ignore=shutil.ignore_patterns("*.py", "__pycache__"))
    return target


def test_cli_ok_on_shipped_images():
    proc = _cli(DATA_DIR)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "E-IMAGE" not in proc.stdout


def test_cli_rejects_non_free_license(data_copy):
    path = data_copy / "images.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["images"][0]["license"] = "CC BY-NC 4.0"
    path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    proc = _cli(data_copy)
    assert proc.returncode == 1
    assert "E-SCHEMA" in proc.stdout or "E-IMAGE-LICENSE" in proc.stdout


def test_cli_unclear_image_warns_and_fails_strict(data_copy, tmp_path):
    path = data_copy / "images.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["images"].append(copy.deepcopy(UNCLEAR))
    path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    no_assets = str(tmp_path / "no_assets")
    proc = _cli(data_copy, "--assets-dir", no_assets)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "W-UNLICENSED-IMAGE" in proc.stdout
    strict = _cli(data_copy, "--assets-dir", no_assets, "--strict")
    assert strict.returncode == 1
    assert "W-UNLICENSED-IMAGE" in strict.stdout


# --------------------------------------------------------------------------- web


def test_about_lists_every_image(client):
    body = client.get("/about").text
    assert 'id="anh"' in body
    for img in load_manifest(DATA_DIR):
        assert html.escape(img["title"], quote=False) in body or html.escape(img["title"]) in body
        if img.get("license_status") == "unclear":
            assert html.escape(img["source_page_url"]) in body
            assert html.escape(img["site_name"], quote=False) in body or html.escape(img["site_name"]) in body
            assert "Chưa rõ giấy phép" in body
        else:
            assert html.escape(img["commons_page_url"]) in body
            assert img["license"] in body
    assert "CC BY-SA" in body


@pytest.mark.parametrize("path", ["/", "/about", "/leaderboard", "/login", "/register", "/play"])
def test_share_meta_on_public_pages(client, path):
    body = client.get(path).text
    assert 'property="og:image" content="http://testserver/static/img/og-image.jpg"' in body
    assert 'name="twitter:card" content="summary_large_image"' in body


def test_og_image_served(client):
    resp = client.get("/static/img/og-image.jpg")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("image/jpeg")


def test_credits_md_lists_every_image():
    text = (REPO / "CREDITS.md").read_text(encoding="utf-8")
    start, end = text.find("<!-- unclear-images:start -->"), text.find("<!-- unclear-images:end -->")
    assert 0 <= start < end, "CREDITS.md needs the unclear-images markers (remove_unclear_images.py uses them)"
    section = text[start:end]
    for img in load_manifest(DATA_DIR):
        if img.get("license_status") == "unclear":
            assert img["source_page_url"] in section, img["id"]
        else:
            assert img["commons_page_url"] in text, img["id"]
