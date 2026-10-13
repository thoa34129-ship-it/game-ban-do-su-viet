"""Image library for the Wikimedia Commons images listed in assets/data/images.json.

- The pure part (parse_manifest, featured_character, event_visual, credit_lines, unclear_credit_lines) has no
  pygame import. Unclear-license entries (license_status "unclear") are skipped when
  config.SHOW_UNCLEAR_IMAGES is False (env BANDO_HIDE_UNCLEAR_IMAGES=1).
- ImageLibrary loads files lazily with pygame.image.load and caches scaled Surfaces by (id, size, mode).
  A missing manifest gives an empty library; a missing or broken file gives None (one "[images]" log line
  per id) so every caller falls back to today's drawn placeholder. No threads, no network (pygbag rules).
"""

import json

from core import config

ROLE_PORTRAIT = "portrait"
ROLE_DOCUMENT = "document"
ROLE_BACKGROUND = "background"
ROLE_THUMBNAIL = "thumbnail"
CACHE_MAX = 64


# --------------------------------------------------------------------------- pure part


def is_unclear(rec):
    """True for an image whose license is unclear (data/images.json license_status "unclear")."""
    return rec.get("license_status") == "unclear" or rec.get("license") == "unknown"


def parse_manifest(data, include_unclear=True):
    """{"records": {id: record}, "index": {(kind, id, role, doc_index): record}}; bad entries are skipped,
    and so are unclear-license entries when include_unclear is False."""
    records, index = {}, {}
    images = data.get("images") if isinstance(data, dict) else None
    for img in images if isinstance(images, list) else []:
        if not isinstance(img, dict):
            continue
        if not include_unclear and is_unclear(img):
            continue
        iid, file = img.get("id"), img.get("file")
        subjects = img.get("subjects")
        if not isinstance(iid, str) or not isinstance(file, str) or not isinstance(subjects, list):
            continue
        records[iid] = img
        for s in subjects:
            if isinstance(s, dict):
                key = (s.get("kind"), s.get("id"), s.get("role"), s.get("doc_index"))
                index.setdefault(key, img)
    return {"records": records, "index": index}


def featured_character(chapter, location, lib):
    """(character_id, record) of the first character with a portrait among the events revealed by `location`
    (reveals_event_ids order, then each event's character_ids order), or None."""
    for eid in location.reveals_event_ids:
        ev = chapter.event_by_id.get(eid)
        if ev is None:
            continue
        for cid in ev.character_ids:
            rec = lib.get("character", cid, ROLE_PORTRAIT)
            if rec is not None:
                return cid, rec
    return None


def event_visual(event, lib):
    """(record, "thumb") for the event's own thumbnail, else (record, "portrait") for the first portrait among
    its characters, else None."""
    rec = lib.get("event", event.id, ROLE_THUMBNAIL)
    if rec is not None:
        return rec, "thumb"
    for cid in event.character_ids:
        rec = lib.get("character", cid, ROLE_PORTRAIT)
        if rec is not None:
            return rec, "portrait"
    return None


def credit_line(rec):
    return "%s – %s (%s)" % (rec.get("title"), rec.get("author"), rec.get("license"))


def _sorted_records(lib):
    return sorted(lib.records.values(), key=lambda r: str(r.get("file")))


def credit_lines(lib):
    """Credits of the freely licensed (Commons) images."""
    return [credit_line(r) for r in _sorted_records(lib) if not is_unclear(r)]


def _host(url):
    # No urllib: keeps the module light and safe on pygbag.
    parts = str(url or "").split("/")
    return parts[2] if len(parts) > 2 else str(url or "")


def unclear_credit_line(rec):
    return "%s – %s, %s (nguồn: %s)" % (
        rec.get("title"), rec.get("site_name"), rec.get("author"), _host(rec.get("source_page_url")))


def unclear_credit_lines(lib):
    """Credits of the unclear-license images (title, site, author, source host)."""
    return [unclear_credit_line(r) for r in _sorted_records(lib) if is_unclear(r)]


# --------------------------------------------------------------------------- library


class ImageLibrary:
    def __init__(self, manifest_path=config.IMAGES_PATH, root=config.IMG_DIR, include_unclear=None):
        self.manifest_path = manifest_path
        self.root = root
        self.include_unclear = config.SHOW_UNCLEAR_IMAGES if include_unclear is None else include_unclear
        self._parsed = None
        self._cache = {}
        self._failed = set()
        self._bg = {}

    def _load(self):
        if self._parsed is None:
            try:
                with open(self.manifest_path, encoding="utf-8") as fh:
                    data = json.load(fh)
            except (OSError, ValueError) as exc:
                print("[images] no manifest:", exc)
                data = {}
            self._parsed = parse_manifest(data, self.include_unclear)
        return self._parsed

    @property
    def records(self):
        return self._load()["records"]

    def get(self, kind, sid, role, doc_index=None):
        return self._load()["index"].get((kind, sid, role, doc_index))

    def _raw(self, rec):
        import pygame

        iid = rec.get("id")
        key = (iid, None, "raw")
        if key in self._cache:
            return self._cache[key]
        if iid in self._failed:
            return None
        try:
            img = pygame.image.load(self.root + "/" + rec["file"])
            if pygame.display.get_surface() is not None:
                img = img.convert_alpha() if img.get_alpha() is not None else img.convert()
        except Exception as exc:  # missing file, corrupt data, unsupported format
            print("[images] cannot load %s: %s" % (iid, exc))
            self._failed.add(iid)
            return None
        self._remember(key, img)
        return img

    def _remember(self, key, surf):
        if len(self._cache) >= CACHE_MAX:
            self._cache.clear()
        self._cache[key] = surf

    def surface(self, rec, size, mode="contain"):
        """The image of `rec` scaled to `size`: "cover" fills (w, h) and crops the centre, "contain" fits inside
        and keeps the aspect ratio (never larger than w x h). None if the file cannot be loaded."""
        if rec is None:
            return None
        import pygame

        w, h = int(size[0]), int(size[1])
        key = (rec.get("id"), (w, h), mode)
        cached = self._cache.get(key)
        if cached is not None:
            return cached
        raw = self._raw(rec)
        if raw is None or w <= 0 or h <= 0:
            return None
        rw, rh = raw.get_size()
        if mode == "cover":
            scale = max(w / float(rw), h / float(rh))
            sw, sh = max(w, int(round(rw * scale))), max(h, int(round(rh * scale)))
            scaled = pygame.transform.smoothscale(raw, (sw, sh))
            out = scaled.subsurface(pygame.Rect((sw - w) // 2, (sh - h) // 2, w, h)).copy()
        else:
            scale = min(w / float(rw), h / float(rh))
            out = pygame.transform.smoothscale(raw, (max(1, int(rw * scale)), max(1, int(rh * scale))))
        self._remember(key, out)
        return out

    def background(self, location_id, size=(config.SCREEN_W, config.SCREEN_H)):
        """Cover-scaled background of a location with theme.BG_IMAGE_OVERLAY on top (cached), or None."""
        key = (location_id, tuple(size))
        if key in self._bg:
            return self._bg[key]
        rec = self.get("location", location_id, ROLE_BACKGROUND)
        out = None
        img = self.surface(rec, size, "cover") if rec is not None else None
        if img is not None:
            import pygame

            from ui import theme

            out = img.copy()
            shade = pygame.Surface(out.get_size(), pygame.SRCALPHA)
            shade.fill(theme.BG_IMAGE_OVERLAY)
            out.blit(shade, (0, 0))
        self._bg[key] = out
        return out


_LIBRARY = None


def get_library():
    global _LIBRARY
    if _LIBRARY is None:
        _LIBRARY = ImageLibrary()
    return _LIBRARY


def clear_cache():
    global _LIBRARY
    _LIBRARY = None
