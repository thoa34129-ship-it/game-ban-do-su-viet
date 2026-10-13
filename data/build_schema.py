"""Write data/schema/content.schema.json from backend/app/content/limits.py.

Usage (from the repo root):
    python data/build_schema.py           # regenerate the schema file
    python data/build_schema.py --check   # exit 1 if the committed file is stale
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent
REPO = DATA_DIR.parent
sys.path.insert(0, str(REPO / "backend"))

from app.content.schema_gen import build_schema  # noqa: E402

SCHEMA_PATH = DATA_DIR / "schema" / "content.schema.json"


def render() -> str:
    return json.dumps(build_schema(), indent=2, ensure_ascii=False) + "\n"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="exit 1 if the schema file is out of date")
    args = parser.parse_args(argv)
    text = render()
    if args.check:
        current = SCHEMA_PATH.read_text(encoding="utf-8") if SCHEMA_PATH.exists() else None
        if current != text:
            print(f"STALE {SCHEMA_PATH.relative_to(REPO).as_posix()}: chạy python data/build_schema.py")
            return 1
        print("OK schema up to date")
        return 0
    SCHEMA_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(SCHEMA_PATH, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    print(f"wrote {SCHEMA_PATH.relative_to(REPO).as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
