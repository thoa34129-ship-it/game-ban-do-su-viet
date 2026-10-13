"""Game test setup: headless SDL drivers before any pygame import, cwd = game/ for relative asset paths."""

import os
import sys
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

GAME_DIR = Path(__file__).resolve().parent.parent
TESTS_DIR = Path(__file__).resolve().parent

if str(GAME_DIR) not in sys.path:
    sys.path.insert(0, str(GAME_DIR))
os.chdir(GAME_DIR)

import pytest  # noqa: E402

from content import loader  # noqa: E402


@pytest.fixture(scope="session")
def bundle_dict():
    return loader.read_json(GAME_DIR / "assets" / "data" / "content_bundle.json")


@pytest.fixture(scope="session")
def content(bundle_dict):
    return loader.load_bundle(bundle_dict)


@pytest.fixture(scope="session")
def map_geo():
    return loader.load_map(GAME_DIR / "assets" / "data" / "vietnam_map.json")


@pytest.fixture(scope="session")
def projection(map_geo):
    from logic.geo import Projection

    return Projection.from_map(map_geo)


@pytest.fixture(scope="session")
def land_mask(map_geo, projection):
    from logic.geo import build_land_mask

    return build_land_mask(map_geo, projection)
