"""Remove every unclear-license image (license_status "unclear" / license "unknown") in one command.

Deletes the image files under game/assets/img, drops their entries from data/images.json, empties the
"Ảnh chưa rõ giấy phép" section of CREDITS.md (between the unclear-images markers) and re-runs
data/build_bundle.py so the game copy of the manifest follows. The web /about page and the in-game credits
are built from the manifest, so they need no edit. Characters without a portrait fall back to the drawn
placeholder with initials.

Stdlib only (no backend import, no Pillow).

Usage (from anywhere):
    python game/tools/remove_unclear_images.py --dry-run   # list what would be removed, change nothing
    python game/tools/remove_unclear_images.py             # remove, then rebuild the bundle
    python game/tools/remove_unclear_images.py --no-bundle # remove, skip build_bundle.py
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
GAME = HERE.parent
REPO = GAME.parent
MANIFEST = REPO / "data" / "images.json"
IMG_DIR = GAME / "assets" / "img"
CREDITS = REPO / "CREDITS.md"
BUILD_BUNDLE = REPO / "data" / "build_bundle.py"

FILE_RE = re.compile(r"^(portraits|documents|backgrounds)/[a-z0-9_]{3,64}\.(jpg|png)$")
START = "<!-- unclear-images:start -->"
END = "<!-- unclear-images:end -->"
EMPTY_SECTION = "_Hiện không dùng ảnh chưa rõ giấy phép._"


def is_unclear(img) -> bool:
    return isinstance(img, dict) and (img.get("license_status") == "unclear" or img.get("license") == "unknown")


def _safe_target(img_dir: Path, file) -> Path | None:
    """The file to delete, or None if `file` is not a plain manifest path inside img_dir."""
    if not isinstance(file, str) or not FILE_RE.match(file):
        return None
    root = img_dir.resolve()
    target = (root / file).resolve()
    if root not in target.parents:
        return None
    return target


def _clear_credits(credits_path: Path, dry_run: bool) -> None:
    if not credits_path.is_file():
        print(f"Ghi chú: không thấy {credits_path}, bỏ qua phần ghi công.")
        return
    text = credits_path.read_text(encoding="utf-8")
    start, end = text.find(START), text.find(END)
    if start < 0 or end < start:
        print(f"Ghi chú: {credits_path.name} không có dấu {START} / {END}, hãy sửa mục ghi công bằng tay.")
        return
    new = text[: start + len(START)] + "\n" + EMPTY_SECTION + "\n" + text[end:]
    if new != text and not dry_run:
        with open(credits_path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(new)
        print(f"Đã làm trống mục \"Ảnh chưa rõ giấy phép\" trong {credits_path.name}.")


def remove_unclear(manifest_path, img_dir, credits_path, dry_run: bool = False) -> list[str]:
    """Remove the unclear-license entries and their files; returns the removed ids ([] if none)."""
    manifest_path, img_dir, credits_path = Path(manifest_path), Path(img_dir), Path(credits_path)
    doc = json.loads(manifest_path.read_text(encoding="utf-8"))
    images = doc.get("images") if isinstance(doc, dict) else None
    if not isinstance(images, list):
        raise SystemExit(f"{manifest_path} không có danh sách \"images\"")
    unclear = [i for i in images if is_unclear(i)]
    if not unclear:
        print("Không có ảnh chưa rõ giấy phép.")
        return []

    prefix = "[dry-run] sẽ xóa" if dry_run else "Đã xóa"
    removed = []
    for img in unclear:
        target = _safe_target(img_dir, img.get("file"))
        if target is None:
            print(f"Cảnh báo: {img.get('id')}: đường dẫn tệp không hợp lệ {img.get('file')!r}, không xóa tệp nào")
        elif target.is_file():
            if not dry_run:
                target.unlink()
            print(f"{prefix} tệp {target}")
        else:
            print(f"{img.get('id')}: tệp {img.get('file')} không tồn tại (chỉ bỏ mục trong manifest)")
        print(f"{prefix} mục {img.get('id')} ({img.get('title')})")
        removed.append(img.get("id"))

    if not dry_run:
        doc["images"] = [i for i in images if not is_unclear(i)]
        with open(manifest_path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(doc, indent=2, ensure_ascii=False) + "\n")
        print(f"Đã ghi lại {manifest_path} ({len(doc['images'])} ảnh còn lại).")
    _clear_credits(credits_path, dry_run)
    return removed


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true", help="only list what would be removed")
    parser.add_argument("--no-bundle", action="store_true", help="do not run data/build_bundle.py afterwards")
    args = parser.parse_args(argv)

    removed = remove_unclear(MANIFEST, IMG_DIR, CREDITS, dry_run=args.dry_run)
    if not removed:
        return 0
    if args.dry_run:
        print(f"[dry-run] {len(removed)} ảnh sẽ bị gỡ; không thay đổi gì.")
        return 0
    code = 0
    if not args.no_bundle:
        code = subprocess.run([sys.executable, str(BUILD_BUNDLE)]).returncode
    print("Tiếp theo: python data\\validate.py, rồi chạy kiểm thử (python -m pytest backend\\tests -q, "
          "python -m pytest game\\tests -q); nếu cần, python game\\build_web.py.")
    return code


if __name__ == "__main__":
    sys.exit(main())
