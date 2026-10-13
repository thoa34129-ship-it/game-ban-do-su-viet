"""Build the bridge spike (design §B19 5a) with the game's bando.tmpl.

Copies game/net/js.py next to the spike's main.py and runs pygbag with cwd = repo root (so the root pygbag.ini
applies). Output: game/tools/bridge_spike/build/web/. Serve it with
GAME_BUILD_DIR=<that folder> and open /play/app/index.html. Delete build/ and js.py afterwards.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent.parent.parent


def main():
    shutil.copyfile(REPO_ROOT / "game" / "net" / "js.py", HERE / "js.py")
    # pygbag 0.9.3 app.py opens main.py with the locale codec (cp1252 on Windows): force UTF-8 mode.
    env = dict(os.environ, PYTHONUTF8="1")
    subprocess.run(
        [sys.executable, "-m", "pygbag", "--build", "--no_opt", "--ume_block", "0",
         "--template", "game/web/bando.tmpl", "--icon", "game/web/favicon.png", "game/tools/bridge_spike"],
        cwd=REPO_ROOT,
        env=env,
        check=True,
    )
    print("spike build ready:", HERE / "build" / "web")
    return 0


if __name__ == "__main__":
    sys.exit(main())
