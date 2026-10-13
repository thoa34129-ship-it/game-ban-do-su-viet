"""game/tools/remove_unclear_images.py: removes only unclear-license files and entries (tmp_path only)."""

import importlib.util
import json
from pathlib import Path

from core.images import ImageLibrary

GAME_DIR = Path(__file__).resolve().parent.parent
_SPEC = importlib.util.spec_from_file_location("remove_unclear_images",
                                               GAME_DIR / "tools" / "remove_unclear_images.py")
tool = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tool)

FREE = {"id": "img_tran_hung_dao", "file": "portraits/tran_hung_dao.jpg", "title": "Tranh Trần Hưng Đạo",
        "author": "Không rõ tác giả", "license": "Public domain", "license_url": None,
        "subjects": [{"kind": "character", "id": "tran_hung_dao", "role": "portrait", "doc_index": None}]}
UNCLEAR = {"id": "img_duong_dinh_nghe", "file": "portraits/duong_dinh_nghe.jpg", "title": "Tượng Dương Đình Nghệ",
           "author": "Không rõ", "license": "unknown", "license_status": "unclear", "site_name": "Báo Ví Dụ",
           "source_page_url": "https://bao.example.vn/x",
           "subjects": [{"kind": "character", "id": "duong_dinh_nghe", "role": "portrait", "doc_index": None}]}
CREDITS = ("# Ghi công\n\n## Ảnh chưa rõ giấy phép\n\n" + tool.START + "\n| `x` | Tượng | [Báo](https://bao.example.vn/x) |\n"
           + tool.END + "\n\n## Nội dung\n")


def setup(tmp_path, entries):
    img_dir = tmp_path / "img"
    for e in entries:
        target = img_dir / e["file"]
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"\xff\xd8\xff" + b"0" * 50)
    manifest = tmp_path / "images.json"
    manifest.write_text(json.dumps({"schema_version": 1, "images": entries}, indent=2, ensure_ascii=False) + "\n",
                        encoding="utf-8")
    credits = tmp_path / "CREDITS.md"
    credits.write_text(CREDITS, encoding="utf-8")
    return manifest, img_dir, credits


def test_removes_only_unclear(tmp_path):
    manifest, img_dir, credits = setup(tmp_path, [FREE, UNCLEAR])
    assert tool.remove_unclear(manifest, img_dir, credits) == ["img_duong_dinh_nghe"]
    assert (img_dir / FREE["file"]).is_file()
    assert not (img_dir / UNCLEAR["file"]).exists()
    raw = manifest.read_bytes().decode("utf-8")
    doc = json.loads(raw)
    assert [i["id"] for i in doc["images"]] == ["img_tran_hung_dao"]
    assert raw == json.dumps(doc, indent=2, ensure_ascii=False) + "\n" and "\r\n" not in raw
    text = credits.read_text(encoding="utf-8")
    assert tool.EMPTY_SECTION in text and "bao.example.vn" not in text
    assert text.startswith("# Ghi công") and text.endswith("## Nội dung\n")
    # Fallback: the removed portrait is gone, the free one stays.
    lib = ImageLibrary(str(manifest), str(img_dir))
    assert lib.get("character", "duong_dinh_nghe", "portrait") is None
    assert lib.get("character", "tran_hung_dao", "portrait") is not None


def test_dry_run_changes_nothing(tmp_path):
    manifest, img_dir, credits = setup(tmp_path, [FREE, UNCLEAR])
    before = (manifest.read_bytes(), credits.read_bytes())
    assert tool.remove_unclear(manifest, img_dir, credits, dry_run=True) == ["img_duong_dinh_nghe"]
    assert (manifest.read_bytes(), credits.read_bytes()) == before
    assert (img_dir / UNCLEAR["file"]).is_file()


def test_second_run_is_a_no_op(tmp_path, capsys):
    manifest, img_dir, credits = setup(tmp_path, [FREE, UNCLEAR])
    tool.remove_unclear(manifest, img_dir, credits)
    before = manifest.read_bytes()
    assert tool.remove_unclear(manifest, img_dir, credits) == []
    assert "Không có ảnh chưa rõ giấy phép." in capsys.readouterr().out
    assert manifest.read_bytes() == before


def test_never_deletes_outside_img_dir(tmp_path):
    evil = dict(UNCLEAR, id="img_evil", file="../evil.jpg")
    manifest, img_dir, credits = setup(tmp_path, [FREE])
    doc = json.loads(manifest.read_text(encoding="utf-8"))
    doc["images"].append(evil)
    manifest.write_text(json.dumps(doc), encoding="utf-8")
    outside = tmp_path / "evil.jpg"
    outside.write_bytes(b"keep")
    assert tool.remove_unclear(manifest, img_dir, credits) == ["img_evil"]
    assert outside.read_bytes() == b"keep"
    assert (img_dir / FREE["file"]).is_file()


def test_missing_markers_still_removes(tmp_path, capsys):
    manifest, img_dir, credits = setup(tmp_path, [UNCLEAR])
    credits.write_text("# Ghi công\n", encoding="utf-8")
    assert tool.remove_unclear(manifest, img_dir, credits) == ["img_duong_dinh_nghe"]
    assert credits.read_text(encoding="utf-8") == "# Ghi công\n"
    assert "không có dấu" in capsys.readouterr().out
