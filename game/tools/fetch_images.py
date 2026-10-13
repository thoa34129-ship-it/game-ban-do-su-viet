"""Download, verify and resize the Wikimedia Commons images listed in data/images.json.

Every entry is re-verified against the Commons API before anything is downloaded: the license must be one
of limits.IMAGE_LICENSES (public domain, CC0, CC BY, CC BY-SA), the file must not be marked non-free and
must not sit in a deletion / copyright-violation / no-permission / freedom-of-panorama category. A rejected
entry stops the run (exit 1) with "BỎ QUA <id>: <lý do>"; the fix is to remove that entry from the manifest.
This tool never edits licenses on its own.

Entries with license_status "unclear" (license "unknown": images from web pages whose license is not clear,
used only for non-commercial learning) skip every Commons check: the default fetch mode downloads their
original_url with a browser-compatible User-Agent and Referer: source_page_url, then resizes them the same way.
Remove them all with game/tools/remove_unclear_images.py.

Needs Pillow (python -m pip install -r game/tools/requirements-tools.txt). Network access only for
--probe, --search, --update-metadata, --page-images, --download and the default fetch mode.

Usage (from anywhere):
    python game/tools/fetch_images.py                    # verify + download + resize every entry
    python game/tools/fetch_images.py --only img_x       # just one entry
    python game/tools/fetch_images.py --update-metadata  # copy author/license/urls from the API into the manifest
    python game/tools/fetch_images.py --probe "File:A.jpg" "File:B.jpg"
    python game/tools/fetch_images.py --search "Bach Dang stakes"
    python game/tools/fetch_images.py --page-images URL  # list the <img> of a web page (src, alt, caption)
    python game/tools/fetch_images.py --download URL --out .agents/x.jpg [--referer PAGE]  # raw bytes, for review
    python game/tools/fetch_images.py --check            # offline: files, dimensions, total size
    python game/tools/fetch_images.py --coverage         # offline: what still has no image ("chưa có ảnh")
"""

from __future__ import annotations

import argparse
import html
import io
import json
import math
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

HERE = Path(__file__).resolve().parent
GAME = HERE.parent
REPO = GAME.parent
DATA_DIR = REPO / "data"
MANIFEST = DATA_DIR / "images.json"
IMG_DIR = GAME / "assets" / "img"
sys.path.insert(0, str(REPO / "backend"))

from app.content import limits  # noqa: E402

API = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = (
    "BanDoSuViet-ImageFetcher/1.0 (educational history game; "
    "https://commons.wikimedia.org/wiki/Commons:User-Agent_policy) python-urllib"
)
EXTERNAL_USER_AGENT = "Mozilla/5.0 (compatible; BanDoSuViet-ImageFetcher/1.0; educational non-commercial)"
UNCLEAR = "unclear"
CANDIDATES_DIR = REPO / ".agents"
THROTTLE_S = 1.0
BATCH = 20
MAX_ATTEMPTS = 5

# Target sizes per directory: (width, height, mode).
TARGETS = {
    "portraits": (192, 240, "cover"),
    "documents": (560, 420, "contain"),
    "backgrounds": (1280, 720, "cover"),
}
JPEG_QUALITY = 80

BAD_CATEGORY_WORDS = (
    "deletion request",
    "copyright violation",
    "no permission",
    "no source",
    "no license",
    "unknown copyright",
    "fop",
    "freedom of panorama",
)
UNKNOWN_AUTHOR = "Không rõ tác giả"
_UNKNOWN_RE = re.compile(r"^\s*(unknown(\s+author)?|author\s+unknown|unknown\s+artist|không rõ)\s*\.?\s*$", re.I)

_last_request = 0.0


# --------------------------------------------------------------------------- HTTP


def _user_agent() -> str:
    contact = os.environ.get("BANDO_UA_CONTACT")
    return f"{USER_AGENT} {contact}" if contact else USER_AGENT


def _get(url: str) -> bytes:
    """GET with throttling and Retry-After handling for 429/503 (and maxlag)."""
    global _last_request
    for attempt in range(1, MAX_ATTEMPTS + 1):
        wait = THROTTLE_S - (time.monotonic() - _last_request)
        if wait > 0:
            time.sleep(wait)
        _last_request = time.monotonic()
        req = urllib.request.Request(url, headers={"User-Agent": _user_agent()})
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                body = resp.read()
        except urllib.error.HTTPError as exc:
            if exc.code in (429, 503) and attempt < MAX_ATTEMPTS:
                delay = _retry_after(exc.headers.get("Retry-After"), attempt)
                print(f"  HTTP {exc.code}, chờ {delay:.0f} s (lần {attempt})", file=sys.stderr)
                time.sleep(delay)
                continue
            raise
        if url.startswith(API) and b'"maxlag"' in body[:300] and attempt < MAX_ATTEMPTS:
            delay = _retry_after(None, attempt)
            print(f"  maxlag, chờ {delay:.0f} s (lần {attempt})", file=sys.stderr)
            time.sleep(delay)
            continue
        return body
    raise RuntimeError(f"không tải được {url}")


def _fetch_external(url: str, referer: str | None, accept_image: bool) -> bytes:
    """GET a non-Commons URL with the same throttle and retry as _get, a browser-compatible User-Agent and a
    Referer. With accept_image, a Content-Type that is not image/* is rejected."""
    global _last_request
    headers = {"User-Agent": EXTERNAL_USER_AGENT}
    if referer:
        headers["Referer"] = referer
    for attempt in range(1, MAX_ATTEMPTS + 1):
        wait = THROTTLE_S - (time.monotonic() - _last_request)
        if wait > 0:
            time.sleep(wait)
        _last_request = time.monotonic()
        req = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                ctype = resp.headers.get("Content-Type", "")
                body = resp.read()
        except urllib.error.HTTPError as exc:
            if exc.code in (429, 503) and attempt < MAX_ATTEMPTS:
                delay = _retry_after(exc.headers.get("Retry-After"), attempt)
                print(f"  HTTP {exc.code}, chờ {delay:.0f} s (lần {attempt})", file=sys.stderr)
                time.sleep(delay)
                continue
            raise
        if accept_image and not ctype.lower().startswith("image/"):
            raise RuntimeError(f"{url} không phải ảnh (Content-Type: {ctype or 'không có'})")
        return body
    raise RuntimeError(f"không tải được {url}")


def _get_external(url: str, referer: str | None) -> bytes:
    return _fetch_external(url, referer, accept_image=True)


def _retry_after(header, attempt: int) -> float:
    try:
        base = float(header) if header else 10.0
    except ValueError:
        base = 10.0
    return base * attempt


def _api(params: dict) -> dict:
    query = {"format": "json", "formatversion": "2", "maxlag": "5", **params}
    return json.loads(_get(API + "?" + urllib.parse.urlencode(query)))


# --------------------------------------------------------------------------- metadata


def _clean_html(value) -> str:
    text = re.sub(r"<[^>]+>", " ", str(value or ""))
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def clean_author(value: str) -> str:
    """Commons Artist/Attribution as plain text: no zero-width chars, no space before punctuation, and
    the "Unknown author Unknown author" doubling of the {{unknown|author}} template collapsed."""
    text = _clean_html(value).replace("\u200b", "").replace("\ufeff", "").strip()
    text = re.sub(r"\s+([.,;:)])", r"\1", text)
    text = re.sub(r"\(\s+", "(", text)
    words = text.split()
    half = len(words) // 2
    if words and len(words) % 2 == 0 and words[:half] == words[half:]:
        text = " ".join(words[:half])
    return text


def normalize_license(short_name: str, code: str = "") -> str | None:
    """Map Commons LicenseShortName/License to one of limits.IMAGE_LICENSES, or None."""
    for raw in (short_name or "", code or ""):
        s = raw.strip()
        low = s.lower().replace("_", " ")
        if low in ("public domain", "pd") or low.startswith("pd-") or low.startswith("pd "):
            return "Public domain"
        if low in ("cc0", "cc-zero", "cc zero", "cc0 1.0", "cc-0"):
            return "CC0"
        m = re.fullmatch(r"cc[\s-]+(by(?:-sa)?)[\s-]+(\d\.\d)", low)
        if m:
            name = f"CC {m.group(1).upper()} {m.group(2)}"
            if name in limits.IMAGE_LICENSES:
                return name
    return None


def _meta(ext: dict, key: str) -> str:
    entry = ext.get(key) or {}
    return entry.get("value", "") if isinstance(entry, dict) else ""


def describe(page: dict) -> dict:
    """Facts about one API page plus the list of reasons to reject it (empty = acceptable)."""
    title = page.get("title", "?")
    reasons: list[str] = []
    if page.get("missing") or page.get("invalid") or not page.get("imageinfo"):
        return {"title": title, "reasons": ["trang không tồn tại trên Commons"], "info": {}}
    info = page["imageinfo"][0]
    ext = info.get("extmetadata") or {}
    short = _clean_html(_meta(ext, "LicenseShortName"))
    code = _clean_html(_meta(ext, "License"))
    lic = normalize_license(short, code)
    if lic is None:
        reasons.append(f"giấy phép không được chấp nhận ({short or code or 'không có'})")
    nonfree = _clean_html(_meta(ext, "NonFree")).lower()
    if nonfree in ("true", "1", "yes"):
        reasons.append("Commons đánh dấu NonFree")
    cats = [c.get("title", "") for c in page.get("categories") or []]
    flagged = [c for c in cats if any(w in c.lower() for w in BAD_CATEGORY_WORDS)]
    if flagged:
        reasons.append("thuộc thể loại cảnh báo: " + "; ".join(flagged))
    license_url = _clean_html(_meta(ext, "LicenseUrl")) or None
    if license_url and license_url.startswith("http://"):
        license_url = "https://" + license_url[len("http://"):]
    artist = clean_author(_meta(ext, "Artist"))
    attribution = clean_author(_meta(ext, "Attribution"))
    if lic and lic.startswith("CC BY") and attribution:
        author = attribution
    else:
        author = artist
    if not author or _UNKNOWN_RE.match(author):
        author = UNKNOWN_AUTHOR
    return {
        "title": title,
        "reasons": reasons,
        "license": lic,
        "license_raw": short or code,
        "license_url": license_url,
        "author": author,
        "artist_raw": artist,
        "attribution_raw": attribution,
        "flagged": flagged,
        "info": info,
        "width": info.get("width"),
        "height": info.get("height"),
        "mime": info.get("mime"),
        "size": info.get("size"),
        "url": info.get("url"),
        "descriptionurl": info.get("descriptionurl"),
        "thumburl": info.get("thumburl"),
    }


def query_pages(titles: list[str], width: int | None = None) -> dict[str, dict]:
    """title -> describe(page). Batches of BATCH titles; follows `continue` for categories."""
    out: dict[str, dict] = {}
    for start in range(0, len(titles), BATCH):
        chunk = titles[start:start + BATCH]
        params = {
            "action": "query",
            "titles": "|".join(chunk),
            "prop": "imageinfo|categories",
            "iiprop": "url|extmetadata|size|mime",
            "cllimit": "max",
        }
        if width:
            params["iiurlwidth"] = str(width)
        pages: dict[str, dict] = {}
        aliases: dict[str, str] = {}
        cont: dict = {}
        while True:
            data = _api({**params, **cont})
            q = data.get("query") or {}
            for n in q.get("normalized") or []:
                aliases[n["to"]] = n["from"]
            for page in q.get("pages") or []:
                merged = pages.setdefault(page["title"], page)
                if merged is not page:
                    merged.setdefault("categories", []).extend(page.get("categories") or [])
                    if page.get("imageinfo") and not merged.get("imageinfo"):
                        merged["imageinfo"] = page["imageinfo"]
            if "continue" not in data:
                break
            cont = data["continue"]
        for t, page in pages.items():
            d = describe(page)
            out[t] = d
            if t in aliases:
                out[aliases[t]] = d
        for t in chunk:
            out.setdefault(t, {"title": t, "reasons": ["trang không tồn tại trên Commons"], "info": {}})
    return out


# --------------------------------------------------------------------------- manifest


def load_manifest() -> dict:
    with open(MANIFEST, encoding="utf-8") as fh:
        return json.load(fh)


def save_manifest(doc: dict) -> None:
    with open(MANIFEST, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(doc, indent=2, ensure_ascii=False) + "\n")


def _select(doc: dict, only: str | None) -> list[dict]:
    images = doc.get("images") or []
    if only:
        images = [i for i in images if i.get("id") == only]
        if not images:
            raise SystemExit(f"không có ảnh id \"{only}\" trong {MANIFEST}")
    return images


# --------------------------------------------------------------------------- image processing


def _request_width(d: dict, directory: str, crop) -> int:
    """Thumbnail width to download: ~2x the target, never more than the original."""
    tw, th, mode = TARGETS[directory]
    w, h = d.get("width") or tw * 2, d.get("height") or th * 2
    x0, y0, x1, y1 = crop or (0, 0, 1, 1)
    cw, ch = max(x1 - x0, 0.01), max(y1 - y0, 0.01)
    aspect = (cw * w) / (ch * h)
    region_w = max(tw, th * aspect) if mode == "cover" else min(tw, th * aspect)
    return int(max(1, min(w, math.ceil(2 * region_w / cw))))


def process(raw: bytes, file: str, crop) -> bytes:
    from PIL import Image

    directory = file.split("/", 1)[0]
    tw, th, mode = TARGETS[directory]
    im = Image.open(io.BytesIO(raw))
    im.load()
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        bg = Image.new("RGB", im.size, (255, 255, 255))
        bg.paste(im, mask=im.split()[-1])
        im = bg
    else:
        im = im.convert("RGB")
    if crop:
        x0, y0, x1, y1 = crop
        W, H = im.size
        im = im.crop((round(x0 * W), round(y0 * H), round(x1 * W), round(y1 * H)))
    W, H = im.size
    if mode == "cover":
        scale = max(tw / W, th / H)
        nw, nh = max(tw, round(W * scale)), max(th, round(H * scale))
        im = im.resize((nw, nh), Image.LANCZOS)
        left, top = (nw - tw) // 2, (nh - th) // 2
        im = im.crop((left, top, left + tw, top + th))
    else:
        scale = min(tw / W, th / H, 1.0)
        if scale < 1.0:
            im = im.resize((max(1, round(W * scale)), max(1, round(H * scale))), Image.LANCZOS)
    buf = io.BytesIO()
    if file.endswith(".png"):
        im.save(buf, "PNG", optimize=True)
    else:
        im.save(buf, "JPEG", quality=JPEG_QUALITY, optimize=True, progressive=False)
    return buf.getvalue()


# --------------------------------------------------------------------------- modes


def cmd_probe(titles: list[str]) -> int:
    results = query_pages(titles)
    for t in titles:
        d = results[t]
        print(f"== {t}")
        if not d.get("info"):
            print("   " + "; ".join(d["reasons"]))
            continue
        print(f"   license      : {d['license']} (Commons: {d['license_raw']})")
        print(f"   license_url  : {d['license_url']}")
        print(f"   author       : {d['author']}")
        if d["attribution_raw"]:
            print(f"   attribution  : {d['attribution_raw']}")
        print(f"   size         : {d['width']}x{d['height']} {d['mime']} {d['size']} bytes")
        print(f"   page         : {d['descriptionurl']}")
        print(f"   flagged cats : {'; '.join(d['flagged']) or '-'}")
        print(f"   verdict      : {'OK' if not d['reasons'] else 'BỎ QUA: ' + '; '.join(d['reasons'])}")
    return 0


def cmd_search(terms: list[str], limit: int) -> int:
    for term in terms:
        data = _api({"action": "query", "list": "search", "srsearch": term, "srnamespace": "6", "srlimit": str(limit)})
        print(f"== search: {term}")
        for hit in (data.get("query") or {}).get("search") or []:
            print(f"   {hit['title']}")
    return 0


def _verify(images: list[dict]) -> tuple[dict, list[str]]:
    results = query_pages([i["commons_title"] for i in images])
    problems = []
    for img in images:
        d = results[img["commons_title"]]
        if d["reasons"]:
            problems.append(f"BỎ QUA {img['id']}: " + "; ".join(d["reasons"]))
    return results, problems


def is_unclear(img: dict) -> bool:
    return img.get("license_status") == UNCLEAR or img.get("license") == limits.IMAGE_UNKNOWN_LICENSE


def _split(images: list[dict]) -> tuple[list[dict], list[dict]]:
    """(commons, unclear)."""
    return [i for i in images if not is_unclear(i)], [i for i in images if is_unclear(i)]


def cmd_update_metadata(only: str | None) -> int:
    doc = load_manifest()
    images, unclear = _split(_select(doc, only))
    for img in unclear:
        if only:
            print(f"{img['id']}: bỏ qua: ảnh chưa rõ giấy phép, không có trên Commons")
    if not images:
        return 0
    results, problems = _verify(images)
    for img in images:
        d = results[img["commons_title"]]
        if d["reasons"]:
            continue
        lic = d["license"]
        img["author"] = d["author"]
        img["license"] = lic
        img["license_url"] = d["license_url"]  # None when Commons gives no URL (usual for PD)
        img["original_url"] = d["url"]
        img["commons_page_url"] = d["descriptionurl"]
        print(f"OK {img['id']}: {lic} – {d['author']}")
    save_manifest(doc)
    for p in problems:
        print(p)
    return 1 if problems else 0


def _write(img: dict, data: bytes) -> None:
    target = IMG_DIR / img["file"]
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)


def cmd_fetch(only: str | None) -> int:
    doc = load_manifest()
    images, unclear = _split(_select(doc, only))
    problems: list[str] = []
    for img in unclear:
        try:
            raw = _get_external(img["original_url"], img["source_page_url"])
            data = process(raw, img["file"], img.get("crop"))
        except Exception as exc:  # network error, not an image, Pillow cannot decode
            problems.append(f"BỎ QUA {img['id']}: {exc}")
            continue
        _write(img, data)
        print(f"OK {img['id']}: {img['file']} ({len(data)} bytes, ảnh chưa rõ giấy phép từ {img['original_url']})")
    if not images:
        for p in problems:
            print(p)
        return 1 if problems else 0
    results, verify_problems = _verify(images)
    problems += verify_problems
    for img in images:
        d = results[img["commons_title"]]
        if d["reasons"]:
            continue
        if d["license"] != img.get("license"):
            problems.append(
                f"BỎ QUA {img['id']}: giấy phép trong manifest ({img.get('license')}) khác Commons ({d['license']})"
            )
            continue
        directory = img["file"].split("/", 1)[0]
        width = _request_width(d, directory, img.get("crop"))
        thumb = query_pages([img["commons_title"]], width=width)[img["commons_title"]]
        url = thumb.get("thumburl") or thumb.get("url")
        if not url:
            problems.append(f"BỎ QUA {img['id']}: API không trả về URL ảnh")
            continue
        raw = _get(url)
        data = process(raw, img["file"], img.get("crop"))
        _write(img, data)
        print(f"OK {img['id']}: {img['file']} ({len(data)} bytes, tải {width}px từ {url})")
    for p in problems:
        print(p)
    return 1 if problems else 0


def cmd_check() -> int:
    from PIL import Image

    doc = load_manifest()
    total = 0
    unclear_total = 0
    unclear_count = 0
    bad = 0
    for img in doc.get("images") or []:
        file = img.get("file", "")
        path = IMG_DIR / file
        directory = file.split("/", 1)[0]
        if not path.is_file():
            print(f"THIẾU {img.get('id')}: {file}")
            bad += 1
            continue
        size = path.stat().st_size
        total += size
        if is_unclear(img):
            unclear_total += size
            unclear_count += 1
        with Image.open(path) as im:
            fmt, (w, h) = im.format, im.size
        mw, mh = limits.IMAGE_MAX_PX.get(directory, (0, 0))
        want = "PNG" if file.endswith(".png") else "JPEG"
        errors = []
        if w > mw or h > mh:
            errors.append(f"vượt {mw}x{mh}")
        if fmt != want:
            errors.append(f"định dạng {fmt} != {want}")
        warn = size > limits.IMAGE_MAX_BYTES.get(directory, size)
        bad += bool(errors)
        status = "LỖI " if errors else ("CẢNH" if warn else "OK  ")
        note = " ".join(errors + ([f"> {limits.IMAGE_MAX_BYTES[directory]} byte"] if warn else []))
        print(f"{status} {file:48s} {w:4d}x{h:<4d} {size:8d} B {note}")
    over = total > limits.IMAGE_BUDGET_BYTES
    print(
        f"Tổng: {len(doc.get('images') or [])} ảnh, {total} byte ({total / 1024 / 1024:.2f} MB); "
        f"ngân sách {limits.IMAGE_BUDGET_BYTES / 1024 / 1024:.0f} MB" + (" -> VƯỢT" if over else " -> OK")
    )
    unclear_over = unclear_total > limits.IMAGE_UNCLEAR_BUDGET_BYTES
    print(
        f"Ảnh chưa rõ giấy phép: {unclear_count} ảnh, {unclear_total} byte; "
        f"ngân sách {limits.IMAGE_UNCLEAR_BUDGET_BYTES / 1024 / 1024:.0f} MB"
        + (" -> LỖI: > 1 MB" if unclear_over else " -> OK")
    )
    return 1 if over or unclear_over or bad else 0


# --------------------------------------------------------------------------- sourcing helpers (web pages)

_SKIP_IMG_WORDS = ("logo", "icon", "avatar", "banner")


class _PageImages(HTMLParser):
    """Collect (url, alt, caption) of every <img>; the caption is the enclosing <figure>'s <figcaption>,
    else the next <em> or <p class*=caption> after the image."""

    def __init__(self, base: str):
        super().__init__(convert_charrefs=True)
        self.base = base
        self.found: list[dict] = []
        self._figure: list[list[dict]] = []
        self._pending: list[dict] = []  # images still waiting for a caption
        self._capture: str | None = None  # "figcaption" | "em" | "p"
        self._buf: list[str] = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "figure":
            self._figure.append([])
        elif tag == "img":
            src = a.get("data-src") or a.get("data-original") or a.get("src") or ""
            if not src and a.get("srcset"):
                src = a["srcset"].split(",")[0].strip().split(" ")[0]
            if not src or src.startswith("data:"):
                return
            url = urllib.parse.urljoin(self.base, src)
            if any(w in url.lower() for w in _SKIP_IMG_WORDS):
                return
            item = {"url": url, "alt": (a.get("alt") or "").strip(), "caption": ""}
            self.found.append(item)
            if self._figure:
                self._figure[-1].append(item)
            self._pending.append(item)
        elif tag == "figcaption" or (tag == "em" and self._pending) or (
            tag == "p" and "caption" in (a.get("class") or "").lower()
        ):
            if self._capture is None:
                self._capture, self._buf = tag, []

    def handle_endtag(self, tag):
        if self._capture == tag:
            text = re.sub(r"\s+", " ", "".join(self._buf)).strip()
            targets = self._figure[-1] if tag == "figcaption" and self._figure else self._pending
            for item in targets:
                if not item["caption"]:
                    item["caption"] = text
            self._pending = []
            self._capture = None
        if tag == "figure" and self._figure:
            self._figure.pop()

    def handle_data(self, data):
        if self._capture is not None:
            self._buf.append(data)


def cmd_page_images(url: str) -> int:
    raw = _fetch_external(url, None, accept_image=False)
    parser = _PageImages(url)
    parser.feed(raw.decode("utf-8", errors="replace"))
    print(f"== {url}: {len(parser.found)} ảnh")
    for n, item in enumerate(parser.found):
        print(f"[{n}] {item['url']}")
        if item["alt"]:
            print(f"     alt    : {item['alt']}")
        if item["caption"]:
            print(f"     caption: {item['caption']}")
    return 0


def cmd_download(url: str, out: str, referer: str | None) -> int:
    target = Path(out).resolve()
    if CANDIDATES_DIR.resolve() not in target.parents:
        print(f"--out phải nằm trong {CANDIDATES_DIR} (chỉ để xem trước)")
        return 2
    raw = _get_external(url, referer)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
    print(f"OK {target} ({len(raw)} bytes)")
    return 0


def cmd_coverage() -> int:
    doc = load_manifest()
    have = {(s["kind"], s["id"], s["role"], s.get("doc_index")) for i in doc.get("images") or [] for s in i["subjects"]}
    chars = json.loads((DATA_DIR / "characters.json").read_text(encoding="utf-8"))["characters"]
    print("Nhân vật chưa có chân dung:")
    for c in chars:
        if ("character", c["id"], "portrait", None) not in have:
            print(f"   - {c['name']} ({c['id']})")
    for path in sorted((DATA_DIR / "chapters").glob("*.json")):
        ch = json.loads(path.read_text(encoding="utf-8"))["chapter"]
        print(f"Chương {ch['id']}:")
        for loc in ch["locations"]:
            for n, d in enumerate(loc["documents"]):
                if ("location", loc["id"], "document", n) not in have:
                    print(f"   - tư liệu chưa có ảnh: {loc['name']} ({loc['id']}) #{n} \"{d['title']}\"")
            if ("location", loc["id"], "background", None) not in have:
                print(f"   - chưa có ảnh nền: {loc['name']} ({loc['id']})")
        for ev in ch["events"]:
            if ("event", ev["id"], "thumbnail", None) not in have:
                print(f"   - sự kiện chưa có ảnh riêng: {ev['id']}")
    return 0


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--probe", nargs="+", metavar="FILE_TITLE", help="show license/author of Commons files")
    group.add_argument("--search", nargs="+", metavar="TERM", help="search Commons files (namespace 6)")
    group.add_argument("--update-metadata", action="store_true", help="fill author/license/urls from the API")
    group.add_argument("--check", action="store_true", help="offline check of the files and total size")
    group.add_argument("--coverage", action="store_true", help="offline list of subjects without an image")
    group.add_argument("--page-images", metavar="URL", help="list the images of a web page (src, alt, caption)")
    group.add_argument("--download", metavar="URL", help="save the raw bytes of an image to --out (for review)")
    parser.add_argument("--out", metavar="PATH", help="target of --download (under .agents/)")
    parser.add_argument("--referer", metavar="URL", help="Referer header of --download")
    parser.add_argument("--only", metavar="ID", help="process only this manifest id")
    parser.add_argument("--limit", type=int, default=15, help="results per --search term")
    args = parser.parse_args(argv)
    if args.page_images:
        return cmd_page_images(args.page_images)
    if args.download:
        if not args.out:
            parser.error("--download cần --out PATH")
        return cmd_download(args.download, args.out, args.referer)
    if args.probe:
        return cmd_probe(args.probe)
    if args.search:
        return cmd_search(args.search, args.limit)
    if args.update_metadata:
        return cmd_update_metadata(args.only)
    if args.check:
        return cmd_check()
    if args.coverage:
        return cmd_coverage()
    return cmd_fetch(args.only)


if __name__ == "__main__":
    sys.exit(main())
