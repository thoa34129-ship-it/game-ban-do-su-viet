"""Validate the content in /data (schema first, then the semantic rules of §B9.3).

Also checks the optional image manifest data/images.json (licenses, references, and the files under
game/assets/img when that directory exists).

Usage (from the repo root):
    python data/validate.py            # exit 1 on any error; warnings are printed
    python data/validate.py --strict   # warnings count as errors
    python data/validate.py --data-dir <dir> [--assets-dir <dir>]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(DATA_DIR.parent / "backend"))

from app.content.validation import (  # noqa: E402
    Issue,
    load_images_file,
    validate_content,
    validate_files,
    validate_images,
    validate_map,
)

ASSETS_DIR = DATA_DIR.parent / "game" / "assets" / "img"


def image_issues(data_dir: Path, files, assets_dir: Path | None) -> list:
    """Schema + semantic rules of data/images.json (optional file). File checks need `assets_dir`."""
    doc, issues = load_images_file(data_dir)
    if doc is not None and not issues:
        root = assets_dir if assets_dir is not None and Path(assets_dir).is_dir() else None
        issues = issues + validate_images(doc, files.characters, files.chapters, root)
    return issues


def run(data_dir: Path, assets_dir: Path | None = ASSETS_DIR) -> list:
    files = validate_files(data_dir)
    issues = list(files.issues)
    if files.has_errors:
        issues.append(Issue("error", "data", "E-SCHEMA: bỏ qua các quy tắc ngữ nghĩa vì có lỗi cấu trúc"))
        return issues
    issues += validate_map(files.map_geo)
    issues += validate_content(files.sources, files.characters, files.chapters, files.map_geo, mode="cli")
    issues += image_issues(data_dir, files, assets_dir)
    return issues


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--strict", action="store_true", help="treat warnings as errors")
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR, help="content directory (default: data/)")
    parser.add_argument(
        "--assets-dir",
        type=Path,
        default=ASSETS_DIR,
        help="image files of data/images.json (default: game/assets/img; skipped if missing)",
    )
    args = parser.parse_args(argv)

    issues = run(args.data_dir, args.assets_dir)
    errors = [i for i in issues if i.level == "error"]
    warnings = [i for i in issues if i.level == "warning"]
    for i in errors:
        print(f"ERROR {i.path}: {i.message}")
    for i in warnings:
        print(f"WARN {i.path}: {i.message}")
    failed = bool(errors) or (args.strict and bool(warnings))
    print(
        f"Tổng kết: {len(errors)} lỗi, {len(warnings)} cảnh báo"
        + (" (--strict: cảnh báo tính là lỗi)" if args.strict else "")
        + (" -> THẤT BẠI" if failed else " -> OK")
    )
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
