"""Read the image manifest (data/images.json) for attribution lists (web /about page).

Stdlib only. Tolerant on purpose: a missing or broken manifest gives an empty list and a logged warning,
because image files are game build assets and must never stop the server from starting. The strict rules
live in validation.validate_images (run by data/validate.py and data/build_bundle.py).
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

log = logging.getLogger(__name__)

CREDIT_KEYS = (
    "title",
    "author",
    "license",
    "license_url",
    "commons_page_url",
    "modifications",
    "file",
    "source_page_url",
    "site_name",
    "license_status",
    "note",
    "retrieved",
)
UNCLEAR = "unclear"


def load_manifest(data_dir) -> list[dict]:
    path = Path(data_dir) / "images.json"
    try:
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh)
    except FileNotFoundError:
        log.warning("image manifest %s not found; no image credits", path)
        return []
    except (OSError, ValueError) as exc:
        log.warning("image manifest %s unreadable: %s", path, exc)
        return []
    images = doc.get("images") if isinstance(doc, dict) else None
    if not isinstance(images, list):
        log.warning("image manifest %s has no 'images' list", path)
        return []
    return [i for i in images if isinstance(i, dict) and isinstance(i.get("file"), str)]


def credits(images) -> list[dict]:
    """One attribution dict per image, sorted by file path."""
    rows = [{k: img.get(k) for k in CREDIT_KEYS} for img in images or [] if isinstance(img, dict)]
    return sorted(rows, key=lambda r: str(r.get("file") or ""))


def split_credits(rows) -> tuple[list[dict], list[dict]]:
    """(free, unclear): unclear rows are the ones with license_status "unclear" (license unknown)."""
    free = [r for r in rows or [] if r.get("license_status") != UNCLEAR]
    unclear = [r for r in rows or [] if r.get("license_status") == UNCLEAR]
    return free, unclear
