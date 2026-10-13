"""Build the web version of the game with pygbag (§B3.9 a-e).

Usage (from anywhere):  python game/build_web.py [--no-ume]
  --no-ume  build with --ume_block 0 (no "click to start" gate); only for automated headless smoke runs.

Steps: (a) refuse to build if `black` is importable or the root pygbag.ini is missing (exit 2); (b) regenerate
game/assets/data/* with data/build_bundle.py; (c) run pygbag with cwd = repo root (pygbag reads pygbag.ini from
the cwd); (d) reject a game.tar.gz that packs tests/tools/web/.pytest_cache (exit 3); (e) warn about changed
source files when git is available. Output: game/build/web/{index.html, game.apk, game.tar.gz, favicon.png}.
"""

import argparse
import importlib.util
import os
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

GAME_DIR = Path(__file__).resolve().parent
REPO_ROOT = GAME_DIR.parent
WEB_DIR = GAME_DIR / "build" / "web"
TAR_PATH = WEB_DIR / "game.tar.gz"
FORBIDDEN_PREFIXES = ("assets/tests/", "assets/tools/", "assets/web/", "assets/.pytest_cache/")
ALLOWED_CHANGES = ("game/build/", "game/assets/data/")

MSG_BLACK = "Môi trường build có cài 'black' – pygbag sẽ tự định dạng lại mã nguồn. Hãy dùng venv build không có black."
MSG_INI = "Thiếu tệp pygbag.ini ở thư mục gốc dự án."
MSG_TAR = "Gói web chứa tệp không được phép: "


def pygbag_command(no_ume=False):
    return [
        sys.executable, "-m", "pygbag", "--build", "--no_opt",
        "--template", "game/web/bando.tmpl",
        "--icon", "game/web/favicon.png",
        "--title", "Bản đồ Sử Việt",
        "--ume_block", "0" if no_ume else "1",
        "game",
    ]


def forbidden_members(tar_path):
    with tarfile.open(tar_path, "r:gz") as tar:
        names = [m.name[2:] if m.name.startswith("./") else m.name for m in tar.getmembers()]
    return sorted(n for n in names if n.startswith(FORBIDDEN_PREFIXES))


def git_warning():
    """(e) Warning only: changed paths outside game/build/ and game/assets/data/ (AC 25). Silent without a repo."""
    if shutil.which("git") is None:
        return
    try:
        inside = subprocess.run(["git", "rev-parse", "--is-inside-work-tree"], cwd=REPO_ROOT,
                                capture_output=True, text=True)
        if inside.returncode != 0 or inside.stdout.strip() != "true":
            return
        out = subprocess.run(["git", "status", "--porcelain", "--", "game"], cwd=REPO_ROOT,
                             capture_output=True, text=True, encoding="utf-8")
    except OSError:
        return
    changed = []
    for line in out.stdout.splitlines():
        path = line[3:].strip().strip('"').replace("\\", "/")
        if path and not path.startswith(ALLOWED_CHANGES):
            changed.append(path)
    if changed:
        print("CẢNH BÁO: các tệp sau đã thay đổi sau khi build: " + ", ".join(changed))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Build the web game with pygbag")
    parser.add_argument("--no-ume", action="store_true", help="--ume_block 0 (automated smoke runs only)")
    args = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):  # Vietnamese messages must not crash a cp1252 pipe
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

    # (a) pygbag's optimizing step runs black over the app folder only on Linux, but the guard stays on every
    # OS (N2): the same venv may be used in the Linux Docker stage.
    if importlib.util.find_spec("black") is not None:
        print(MSG_BLACK, file=sys.stderr)
        return 2
    if not (REPO_ROOT / "pygbag.ini").is_file():
        print(MSG_INI, file=sys.stderr)
        return 2

    # (b) regenerate the bundled content
    res = subprocess.run([sys.executable, str(REPO_ROOT / "data" / "build_bundle.py")], cwd=REPO_ROOT)
    if res.returncode != 0:
        print("data/build_bundle.py thất bại (mã %d)" % res.returncode, file=sys.stderr)
        return res.returncode

    # (c) pygbag 0.9.3 opens main.py with the locale codec (cp1252 on Windows): force UTF-8 mode
    env = dict(os.environ, PYTHONUTF8="1")
    try:
        subprocess.run(pygbag_command(args.no_ume), cwd=REPO_ROOT, env=env, check=True)
    except subprocess.CalledProcessError as exc:
        print("pygbag thất bại (mã %d)" % exc.returncode, file=sys.stderr)
        return exc.returncode or 1

    # (d) the archive must not contain tests/tools/web/.pytest_cache (N3)
    if not TAR_PATH.is_file():
        print("Không tìm thấy " + str(TAR_PATH), file=sys.stderr)
        return 3
    bad = forbidden_members(TAR_PATH)
    if bad:
        print(MSG_TAR + ", ".join(bad), file=sys.stderr)
        return 3

    # (e)
    git_warning()
    print("Đã build bản web: " + str(WEB_DIR))
    return 0


if __name__ == "__main__":
    sys.exit(main())
