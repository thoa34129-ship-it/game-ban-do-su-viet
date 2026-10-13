"""Build the offline game bundle from /data.

Writes game/assets/data/content_bundle.json (UTF-8, compact), copies data/map/vietnam_map.json to
game/assets/data/vietnam_map.json and data/images.json (the image manifest) to game/assets/data/images.json.
Refuses to write anything if validation (content and images) reports errors.

Usage (from the repo root):
    python data/build_bundle.py
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent
REPO = DATA_DIR.parent
sys.path.insert(0, str(REPO / "backend"))

from app.content.bundle import build_bundle  # noqa: E402
from app.content.validation import (  # noqa: E402
    load_images_file,
    validate_content,
    validate_files,
    validate_images,
    validate_map,
)

OUT_DIR = REPO / "game" / "assets" / "data"
IMG_DIR = REPO / "game" / "assets" / "img"
EMPTY_IMAGES = '{"schema_version": 1, "images": []}\n'


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    files = validate_files(DATA_DIR)
    issues = list(files.issues)
    if not files.has_errors:
        issues += validate_map(files.map_geo)
        issues += validate_content(files.sources, files.characters, files.chapters, files.map_geo, mode="cli")
        images_doc, image_issues = load_images_file(DATA_DIR)
        issues += image_issues
        if images_doc is not None and not image_issues:
            issues += validate_images(
                images_doc, files.characters, files.chapters, IMG_DIR if IMG_DIR.is_dir() else None
            )
    errors = [i for i in issues if i.level == "error"]
    if errors:
        for i in errors:
            print(f"ERROR {i.path}: {i.message}")
        print(f"Không ghi bundle: {len(errors)} lỗi. Chạy python data/validate.py để xem chi tiết.")
        return 1

    bundle = build_bundle(files.chapters, files.sources, files.characters)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUT_DIR / "content_bundle.json"
    data = json.dumps(bundle, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    out_path.write_bytes(data)
    shutil.copyfile(DATA_DIR / "map" / "vietnam_map.json", OUT_DIR / "vietnam_map.json")
    images_src = DATA_DIR / "images.json"
    if images_src.exists():
        shutil.copyfile(images_src, OUT_DIR / "images.json")
    else:
        (OUT_DIR / "images.json").write_text(EMPTY_IMAGES, encoding="utf-8", newline="\n")
    print(
        f"wrote {out_path.relative_to(REPO).as_posix()} ({len(data)} bytes, content_version "
        f"{bundle['content_version']}), game/assets/data/vietnam_map.json and game/assets/data/images.json"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
