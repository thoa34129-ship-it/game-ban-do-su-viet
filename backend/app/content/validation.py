"""Shared content validator (§B9.3 + plan.md §3 M1, M2, M6, N7, N14).

Imports only the stdlib and jsonschema, so data/validate.py, data/build_bundle.py, the seed and the
admin services all run exactly the same rules. Issue paths use entity ids, never entity indexes:
`chapters/<cid>/events/<eid>/sources`, `sources/<sid>`, `map/anchors/<key>`; JSON Schema errors use
`<file>#/<json pointer>`.
"""

from __future__ import annotations

import json
import math
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from . import limits
from .schema_gen import SCHEMA_DIALECT, build_schema

# The 15 anchors of §B11.4 that the mainland outline must pass through (within 0.15°).
ANCHORS: dict[str, tuple[float, float]] = {
    "a_pa_chai": (102.14, 22.40),
    "lung_cu": (105.32, 23.37),
    "mong_cai": (107.97, 21.54),
    "hai_phong": (106.75, 20.70),
    "kim_son": (106.10, 19.95),
    "dong_hoi": (106.62, 17.48),
    "da_nang": (108.22, 16.07),
    "quy_nhon": (109.22, 13.78),
    "mui_doi": (109.46, 12.65),
    "phan_thiet": (108.10, 10.93),
    "vung_tau": (107.08, 10.35),
    "mui_ca_mau": (104.72, 8.60),
    "ha_tien": (104.48, 10.38),
    "nga_ba_dong_duong": (107.55, 14.72),
    "lao_bao": (106.60, 16.62),
}
ANCHOR_TOLERANCE_DEG = 0.15
MIN_MAINLAND_VERTICES = 60
ARCHIPELAGO_LABELS = {
    "hoang_sa": "Quần đảo Hoàng Sa (Việt Nam)",
    "truong_sa": "Quần đảo Trường Sa (Việt Nam)",
}
SEA_LABEL = "Biển Đông"
ALLOWED_K = (120, 160)

NODE_MIN_DISTANCE_PX = 56
COAST_TOLERANCE_DEG = 0.10
NODE_LAND_TOLERANCE_PX = 40

SOURCE_KINDS = ("primary", "scholarly", "textbook", "web")


@dataclass(frozen=True)
class Issue:
    level: str  # "error" | "warning"
    path: str
    message: str


class _Out:
    def __init__(self) -> None:
        self.issues: list[Issue] = []

    def err(self, code: str, path: str, message: str) -> None:
        self.issues.append(Issue("error", path, f"{code}: {message}"))

    def warn(self, code: str, path: str, message: str) -> None:
        self.issues.append(Issue("warning", path, f"{code}: {message}"))


# --------------------------------------------------------------------------- schema

_SCHEMA_CACHE: dict | None = None


def load_schema() -> dict:
    """The structural schema (identical to data/schema/content.schema.json, checked by a test)."""
    global _SCHEMA_CACHE
    if _SCHEMA_CACHE is None:
        _SCHEMA_CACHE = build_schema()
    return _SCHEMA_CACHE


def _pointer(parts) -> str:
    return "".join("/" + str(p).replace("~", "~0").replace("/", "~1") for p in parts)


def schema_issues(document, def_name: str, label: str) -> list[Issue]:
    """Validate `document` against `$defs/<def_name>`; paths are `<label>#<json pointer>`."""
    from jsonschema import Draft202012Validator

    schema = load_schema()
    validator = Draft202012Validator(
        {"$schema": SCHEMA_DIALECT, "$defs": schema["$defs"], "$ref": f"#/$defs/{def_name}"}
    )
    found = []
    for error in validator.iter_errors(document):
        found.append((_pointer(error.absolute_path), error.message))
    found.sort()
    return [Issue("error", f"{label}#{ptr}", f"E-SCHEMA: {msg}") for ptr, msg in found]


@dataclass
class DataFiles:
    """Content loaded from a /data directory, plus the load and schema issues."""

    sources: list = field(default_factory=list)
    characters: list = field(default_factory=list)
    chapters: list = field(default_factory=list)  # chapter objects, ordered by file name
    map_geo: dict | None = None
    issues: list = field(default_factory=list)

    @property
    def has_errors(self) -> bool:
        return any(i.level == "error" for i in self.issues)


def _load_json(path: Path, label: str, issues: list):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        issues.append(Issue("error", label, "E-SCHEMA: không tìm thấy tệp"))
    except (OSError, ValueError) as exc:
        issues.append(Issue("error", label, f"E-SCHEMA: JSON không hợp lệ: {exc}"))
    return None


def validate_files(data_dir) -> DataFiles:
    """Load /data and run the JSON Schema first. Semantic rules (validate_map / validate_content) must
    only run when `has_errors` is False; content of a file with schema errors is not returned."""
    root = Path(data_dir)
    out = DataFiles()

    doc = _load_json(root / "sources.json", "sources.json", out.issues)
    if doc is not None:
        errs = schema_issues(doc, "sourcesFile", "sources.json")
        out.issues.extend(errs)
        if not errs:
            out.sources = doc["sources"]

    doc = _load_json(root / "characters.json", "characters.json", out.issues)
    if doc is not None:
        errs = schema_issues(doc, "charactersFile", "characters.json")
        out.issues.extend(errs)
        if not errs:
            out.characters = doc["characters"]

    chapter_dir = root / "chapters"
    files = sorted(chapter_dir.glob("*.json")) if chapter_dir.is_dir() else []
    if not files:
        out.issues.append(Issue("error", "chapters", "E-SCHEMA: không có tệp chương nào"))
    for path in files:
        label = f"chapters/{path.name}"
        doc = _load_json(path, label, out.issues)
        if doc is None:
            continue
        errs = schema_issues(doc, "chapterFile", label)
        out.issues.extend(errs)
        if not errs:
            out.chapters.append(doc["chapter"])

    doc = _load_json(root / "map" / "vietnam_map.json", "map/vietnam_map.json", out.issues)
    if doc is not None:
        if isinstance(doc, dict):
            out.map_geo = doc
        else:
            out.issues.append(Issue("error", "map/vietnam_map.json", "E-SCHEMA: phải là một object"))
    return out


# --------------------------------------------------------------------------- geometry


def _is_number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _valid_ring(points) -> bool:
    return (
        isinstance(points, list)
        and len(points) >= 3
        and all(isinstance(p, (list, tuple)) and len(p) == 2 and all(_is_number(c) for c in p) for p in points)
    )


def _point_in_polygon(x: float, y: float, ring) -> bool:
    inside = False
    n = len(ring)
    j = n - 1
    for i in range(n):
        xi, yi = ring[i]
        xj, yj = ring[j]
        if (yi > y) != (yj > y):
            x_cross = xi + (y - yi) * (xj - xi) / (yj - yi)
            if x < x_cross:
                inside = not inside
        j = i
    return inside


def _segment_distance(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    dx, dy = bx - ax, by - ay
    length_sq = dx * dx + dy * dy
    t = 0.0 if length_sq == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / length_sq))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _ring_distance(x: float, y: float, ring) -> float:
    n = len(ring)
    return min(_segment_distance(x, y, *ring[i - 1], *ring[i]) for i in range(n))


def _land_distance(x: float, y: float, rings) -> float:
    """0 if (x, y) is inside any ring, else the distance to the nearest ring boundary."""
    if any(_point_in_polygon(x, y, r) for r in rings):
        return 0.0
    return min(_ring_distance(x, y, r) for r in rings)


def project(projection: dict, lon: float, lat: float) -> tuple[float, float]:
    k = projection["K"]
    return ((lon - projection["lon0"]) * k, (projection["lat0"] - lat) * k)


def _valid_projection(p) -> bool:
    return (
        isinstance(p, dict)
        and p.get("K") in ALLOWED_K
        and _is_number(p.get("lon0"))
        and _is_number(p.get("lat0"))
    )


def _land_rings(map_geo) -> list | None:
    """Mainland plus walkable islands in lon/lat, or None if the geometry is unusable."""
    if not isinstance(map_geo, dict) or not _valid_ring(map_geo.get("mainland")):
        return None
    rings = [map_geo["mainland"]]
    for island in map_geo.get("islands") or []:
        if isinstance(island, dict) and island.get("walkable") is True and _valid_ring(island.get("points")):
            rings.append(island["points"])
    return rings


# --------------------------------------------------------------------------- map file


def validate_map(map_geo) -> list[Issue]:
    out = _Out()
    code = "E-MAP-FILE"
    if not isinstance(map_geo, dict):
        out.err(code, "map", "tệp bản đồ phải là một object")
        return out.issues
    if map_geo.get("schema_version") != 1:
        out.err(code, "map/schema_version", "schema_version phải bằng 1")
    if not _valid_projection(map_geo.get("projection")):
        out.err(code, "map/projection", f"thiếu projection {{K, lon0, lat0}} hoặc K không thuộc {ALLOWED_K}")

    mainland = map_geo.get("mainland")
    if not _valid_ring(mainland):
        out.err(code, "map/mainland", "mainland phải là danh sách điểm [lon, lat]")
    elif len(mainland) < MIN_MAINLAND_VERTICES:
        out.err(code, "map/mainland", f"mainland cần ≥{MIN_MAINLAND_VERTICES} đỉnh (hiện có {len(mainland)})")
    if _valid_ring(mainland):
        for key, (alon, alat) in ANCHORS.items():
            nearest = min(math.hypot(p[0] - alon, p[1] - alat) for p in mainland)
            if nearest > ANCHOR_TOLERANCE_DEG:
                out.err(
                    code,
                    f"map/anchors/{key}",
                    f"không có đỉnh nào cách điểm mốc ({alon}, {alat}) trong {ANCHOR_TOLERANCE_DEG}° "
                    f"(gần nhất {nearest:.3f}°)",
                )

    islands = map_geo.get("islands")
    if not isinstance(islands, list):
        out.err(code, "map/islands", "islands phải là một danh sách")
    else:
        for i, island in enumerate(islands):
            iid = island.get("id") if isinstance(island, dict) else None
            path = f"map/islands/{iid if isinstance(iid, str) else i}"
            if not (
                isinstance(island, dict)
                and isinstance(iid, str)
                and isinstance(island.get("name"), str)
                and isinstance(island.get("walkable"), bool)
                and _valid_ring(island.get("points"))
            ):
                out.err(code, path, "đảo cần id, name, walkable (bool) và ≥3 điểm")

    archipelagos = map_geo.get("archipelagos")
    by_id = {}
    if isinstance(archipelagos, list):
        by_id = {a.get("id"): a for a in archipelagos if isinstance(a, dict)}
    for aid, label in ARCHIPELAGO_LABELS.items():
        arch = by_id.get(aid)
        if arch is None:
            out.err(code, f"map/archipelagos/{aid}", "thiếu quần đảo")
        elif arch.get("label") != label:
            out.err(code, f"map/archipelagos/{aid}", f"nhãn phải đúng là \"{label}\"")
        elif not isinstance(arch.get("islands"), list) or not arch["islands"]:
            out.err(code, f"map/archipelagos/{aid}", "quần đảo cần danh sách đảo")

    labels = map_geo.get("labels")
    texts = [lb.get("text") for lb in labels if isinstance(lb, dict)] if isinstance(labels, list) else []
    if SEA_LABEL not in texts:
        out.err(code, "map/labels", f"thiếu nhãn \"{SEA_LABEL}\"")
    return out.issues


# --------------------------------------------------------------------------- content helpers


def _text(out: _Out, key: str, value, path: str) -> None:
    lo, hi = limits.TEXT[key]
    if value is None:
        if key not in limits.NULLABLE_TEXT:
            out.err("E-LIMITS", path, "bắt buộc phải có giá trị")
        return
    if not isinstance(value, str):
        out.err("E-LIMITS", path, "phải là chuỗi")
        return
    if not lo <= len(value) <= hi:
        out.err("E-LIMITS", path, f"độ dài {len(value)} ngoài khoảng {lo}–{hi} ký tự")
    if key == "source.url" and not value.startswith(limits.URL_PREFIX):
        out.err("E-LIMITS", path, f"URL phải bắt đầu bằng \"{limits.URL_PREFIX}\"")


def _list(out: _Out, key: str, value, path: str) -> bool:
    """E-LIMITS on a list size. Returns True if `value` is a list (so its items can be checked)."""
    if not isinstance(value, list):
        out.err("E-LIMITS", path, "phải là danh sách")
        return False
    lo, hi = limits.LISTS[key]
    if not lo <= len(value) <= hi:
        out.err("E-LIMITS", path, f"số phần tử {len(value)} ngoài khoảng {lo}–{hi}")
    return True


def _range(out: _Out, key: str, value, path: str, integer: bool = True) -> None:
    lo, hi = limits.RANGES[key]
    ok_type = _is_int(value) if integer else _is_number(value)
    if not ok_type:
        out.err("E-RANGE", path, "phải là số nguyên" if integer else "phải là số")
    elif not lo <= value <= hi:
        out.err("E-RANGE", path, f"giá trị {value} ngoài khoảng [{lo}, {hi}]")


def _strings(obj, path: str):
    """Yield (path, string) for every string value nested in obj (list items use their index)."""
    if isinstance(obj, str):
        yield path, obj
    elif isinstance(obj, dict):
        for k, v in obj.items():
            yield from _strings(v, f"{path}/{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from _strings(v, f"{path}/{i}")


def _nfc(out: _Out, obj, path: str, skip: tuple = ()) -> None:
    if isinstance(obj, dict):
        items = [(k, v) for k, v in obj.items() if k not in skip]
        for k, v in items:
            for p, s in _strings(v, f"{path}/{k}"):
                if unicodedata.normalize("NFC", s) != s:
                    out.err("E-NFC", p, "chuỗi chưa chuẩn hóa Unicode NFC")


def _ids(items) -> list:
    return [x.get("id") if isinstance(x, dict) else None for x in items or []]


# --------------------------------------------------------------------------- content rules


def validate_content(sources, characters, chapters, map_geo, mode: str = "cli") -> list[Issue]:
    if mode not in ("cli", "admin"):
        raise ValueError(f"unknown mode {mode!r}")
    out = _Out()
    sources = [s for s in sources or [] if isinstance(s, dict)]
    characters = [c for c in characters or [] if isinstance(c, dict)]
    chapters = [c for c in chapters or [] if isinstance(c, dict)]

    _check_unique(out, sources, characters, chapters)
    source_kind = {s.get("id"): s.get("kind") for s in sources}
    character_ids = {c.get("id") for c in characters}

    # Sources and characters: limits, ranges, NFC.
    for s in sources:
        sp = f"sources/{s.get('id')}"
        if s.get("kind") not in SOURCE_KINDS:
            out.err("E-LIMITS", f"{sp}/kind", f"kind phải thuộc {SOURCE_KINDS}")
        for key in ("title", "author", "publisher", "url", "note"):
            _text(out, f"source.{key}", s.get(key), f"{sp}/{key}")
        if s.get("year") is not None:
            _range(out, "year", s.get("year"), f"{sp}/year")
        _nfc(out, s, sp)
    for c in characters:
        cp = f"characters/{c.get('id')}"
        for key in ("name", "title", "lifespan", "bio"):
            _text(out, f"character.{key}", c.get(key), f"{cp}/{key}")
        alt = c.get("alt_names")
        if _list(out, "character.alt_names", alt, f"{cp}/alt_names"):
            for i, name in enumerate(alt):
                _text(out, "character.alt_name", name, f"{cp}/alt_names/{i}")
        _nfc(out, c, cp)

    _check_chapter_order(out, chapters)
    for ch in chapters:
        _check_chapter(out, ch, source_kind, character_ids, map_geo)

    if mode == "cli" and len(chapters) != 3:
        out.err("E-COUNTS", "chapters", f"cần đúng 3 chương (hiện có {len(chapters)})")
    return list(dict.fromkeys(out.issues))  # drop exact duplicates, keep order


def _check_unique(out: _Out, sources, characters, chapters) -> None:
    def dup(kind: str, entries) -> None:
        seen = set()
        for path, eid in entries:
            if eid in seen:
                out.err("E-ID-UNIQUE", path, f"id {kind} \"{eid}\" bị trùng")
            seen.add(eid)

    dup("nguồn", [(f"sources/{i}", i) for i in _ids(sources)])
    dup("nhân vật", [(f"characters/{i}", i) for i in _ids(characters)])
    dup("chương", [(f"chapters/{i}", i) for i in _ids(chapters)])
    locs, events, questions, fragments = [], [], [], []
    for ch in chapters:
        cid = ch.get("id")
        for loc in ch.get("locations") or []:
            if not isinstance(loc, dict):
                continue
            lp = f"chapters/{cid}/locations/{loc.get('id')}"
            locs.append((lp, loc.get("id")))
            frag = loc.get("fragment")
            if isinstance(frag, dict):
                fragments.append((f"{lp}/fragment", frag.get("id")))
        events += [(f"chapters/{cid}/events/{i}", i) for i in _ids(ch.get("events"))]
        questions += [(f"chapters/{cid}/questions/{i}", i) for i in _ids(ch.get("questions"))]
    dup("địa điểm", locs)
    dup("sự kiện", events)
    dup("câu hỏi", questions)
    dup("mảnh ghép", fragments)
    location_ids = {i for _, i in locs}
    for path, fid in fragments:
        if fid in location_ids:
            out.err("E-ID-UNIQUE", path, f"id mảnh ghép \"{fid}\" trùng với id một địa điểm")


def _check_chapter_order(out: _Out, chapters) -> None:
    n = len(chapters)
    orders = [ch.get("order") for ch in chapters]
    if sorted(o for o in orders if _is_int(o)) != list(range(1, n + 1)):
        for ch, o in zip(chapters, orders):
            if not _is_int(o) or not 1 <= o <= n or orders.count(o) > 1:
                out.err(
                    "E-CHRONO",
                    f"chapters/{ch.get('id')}/order",
                    f"order của các chương phải là một hoán vị của 1..{n} (giá trị {o!r})",
                )
    ordered = sorted((ch for ch in chapters if _is_int(ch.get("order"))), key=lambda c: c["order"])
    for prev, cur in zip(ordered, ordered[1:]):
        if _is_int(prev.get("start_year")) and _is_int(cur.get("start_year")):
            if cur["start_year"] < prev["start_year"]:
                out.err(
                    "E-CHRONO",
                    f"chapters/{cur.get('id')}/start_year",
                    "start_year của các chương phải không giảm theo order",
                )


def _check_chapter(out: _Out, ch: dict, source_kind: dict, character_ids: set, map_geo) -> None:
    cid = ch.get("id")
    cp = f"chapters/{cid}"
    locations = [x for x in ch.get("locations") or [] if isinstance(x, dict)]
    events = [x for x in ch.get("events") or [] if isinstance(x, dict)]
    questions = [x for x in ch.get("questions") or [] if isinstance(x, dict)]
    loc_ids = {x.get("id") for x in locations}
    event_ids = {x.get("id") for x in events}

    # ---- chapter fields
    for key in ("title", "subtitle", "period_label", "intro"):
        _text(out, f"chapter.{key}", ch.get(key), f"{cp}/{key}")
    _range(out, "chapter.order", ch.get("order"), f"{cp}/order")
    _range(out, "year", ch.get("start_year"), f"{cp}/start_year")
    _range(out, "year", ch.get("end_year"), f"{cp}/end_year")
    start, end = ch.get("start_year"), ch.get("end_year")
    years_ok = _is_int(start) and _is_int(end)
    if years_ok and start > end:
        out.err("E-RANGE", f"{cp}/end_year", "start_year phải ≤ end_year")
    _nfc(out, ch, cp, skip=("locations", "events", "questions"))

    # ---- locations
    for loc in locations:
        lp = f"{cp}/locations/{loc.get('id')}"
        _check_location_fields(out, loc, lp, source_kind)
        reqs = loc.get("unlock_requires")
        if isinstance(reqs, list):
            for r in reqs:
                if r not in loc_ids:
                    out.err("E-REF", f"{lp}/unlock_requires", f"\"{r}\" không phải địa điểm của chương này")
        if not isinstance(loc.get("fragment"), dict) or not loc["fragment"].get("id"):
            out.err("E-COUNTS", f"{lp}/fragment", "mỗi địa điểm cần đúng một mảnh ghép")
        _nfc(out, loc, lp)

    # ---- events
    for ev in events:
        ep = f"{cp}/events/{ev.get('id')}"
        _check_event(out, ev, ep, loc_ids, source_kind, character_ids)
        year = ev.get("year")
        if _is_int(year) and _is_int(ev.get("sort_key")) and ev["sort_key"] // 100 != year:
            out.err("E-CHRONO", f"{ep}/sort_key", f"sort_key // 100 phải bằng year ({year})")
        if _is_int(year) and years_ok and not start - 5 <= year <= end + 5:
            out.err("E-CHRONO", f"{ep}/year", f"năm {year} ngoài khoảng [{start - 5}, {end + 5}] của chương")
        _nfc(out, ev, ep)

    # ---- questions
    per_location: dict = {}
    for q in questions:
        qp = f"{cp}/questions/{q.get('id')}"
        _check_question(out, q, qp)
        lid = q.get("location_id")
        if lid is not None:
            if lid not in loc_ids:
                out.err("E-REF", f"{qp}/location_id", f"\"{lid}\" không phải địa điểm của chương này")
            else:
                per_location[lid] = per_location.get(lid, 0) + 1
        eid = q.get("event_id")
        if eid is not None and eid not in event_ids:
            out.err("E-REF", f"{qp}/event_id", f"\"{eid}\" không phải sự kiện của chương này")
        _nfc(out, q, qp)
    for loc in locations:
        count = per_location.get(loc.get("id"), 0)
        if not 1 <= count <= 2:
            out.err("E-QUESTION", f"{cp}/locations/{loc.get('id')}", f"mỗi địa điểm cần 1–2 câu hỏi (hiện có {count})")

    # ---- E-COVERAGE
    revealed: dict = {}
    for ev in events:
        rid = ev.get("revealed_by_location_id")
        if rid is None or rid not in loc_ids:
            out.err(
                "E-COVERAGE",
                f"{cp}/events/{ev.get('id')}/revealed_by_location_id",
                f"phải là id một địa điểm của chương này (giá trị {rid!r})",
            )
        else:
            revealed[rid] = revealed.get(rid, 0) + 1
    for loc in locations:
        if not revealed.get(loc.get("id")):
            out.err("E-COVERAGE", f"{cp}/locations/{loc.get('id')}", "địa điểm phải hé lộ ≥1 sự kiện")

    # ---- E-TIMELINE
    timeline = [ev for ev in events if ev.get("in_timeline") is True]
    if len(timeline) < 5:
        out.err("E-TIMELINE", f"{cp}/events", f"cần ≥5 sự kiện in_timeline (hiện có {len(timeline)})")
    if len({ev.get("sort_key") for ev in timeline}) < 4:
        out.err("E-TIMELINE", f"{cp}/events", "các sự kiện trên dòng thời gian cần ≥4 giá trị sort_key khác nhau")

    # ---- E-UNLOCK
    _check_unlock(out, cp, locations, loc_ids)

    # ---- E-COUNTS
    ev_lo, ev_hi = limits.CHAPTER_EVENTS
    if not ev_lo <= len(events) <= ev_hi:
        out.err("E-COUNTS", f"{cp}/events", f"cần {ev_lo}–{ev_hi} sự kiện (hiện có {len(events)})")
    if not 5 <= len(locations) <= 7:
        out.err("E-COUNTS", f"{cp}/locations", f"cần 5–7 địa điểm (hiện có {len(locations)})")
    if len(questions) < 5:
        out.err("E-COUNTS", f"{cp}/questions", f"cần ≥5 câu hỏi (hiện có {len(questions)})")
    if not any(q.get("type") == "order" for q in questions):
        out.err("E-COUNTS", f"{cp}/questions", "cần ≥1 câu hỏi loại order")

    # ---- E-MAP
    _check_map(out, cp, locations, map_geo)


def _check_location_fields(out: _Out, loc: dict, lp: str, source_kind: dict) -> None:
    _text(out, "location.name", loc.get("name"), f"{lp}/name")
    _text(out, "location.description", loc.get("description"), f"{lp}/description")
    _range(out, "lon", loc.get("lon"), f"{lp}/lon", integer=False)
    _range(out, "lat", loc.get("lat"), f"{lp}/lat", integer=False)
    off = loc.get("map_offset")
    if not (isinstance(off, list) and len(off) == 2):
        out.err("E-RANGE", f"{lp}/map_offset", "map_offset phải là [dx, dy]")
    else:
        for i, v in enumerate(off):
            _range(out, "map_offset", v, f"{lp}/map_offset/{i}")
    _list(out, "location.unlock_requires", loc.get("unlock_requires"), f"{lp}/unlock_requires")
    npc = loc.get("npc")
    if not isinstance(npc, dict):
        out.err("E-LIMITS", f"{lp}/npc", "npc phải là object {name, title}")
    else:
        _text(out, "npc.name", npc.get("name"), f"{lp}/npc/name")
        _text(out, "npc.title", npc.get("title"), f"{lp}/npc/title")
        if "appearance" in npc:
            _check_appearance(out, npc["appearance"], f"{lp}/npc/appearance")
    dialogue = loc.get("dialogue")
    if _list(out, "location.dialogue", dialogue, f"{lp}/dialogue"):
        for i, line in enumerate(dialogue):
            line = line if isinstance(line, dict) else {}
            _text(out, "dialogue.speaker", line.get("speaker"), f"{lp}/dialogue/{i}/speaker")
            _text(out, "dialogue.text", line.get("text"), f"{lp}/dialogue/{i}/text")
    documents = loc.get("documents")
    if _list(out, "location.documents", documents, f"{lp}/documents"):
        for i, doc in enumerate(documents):
            doc = doc if isinstance(doc, dict) else {}
            dp = f"{lp}/documents/{i}"
            _text(out, "document.title", doc.get("title"), f"{dp}/title")
            _text(out, "document.body", doc.get("body"), f"{dp}/body")
            refs = doc.get("source_refs")
            if _list(out, "document.source_refs", refs, f"{dp}/source_refs"):
                for ref in refs:
                    ref = ref if isinstance(ref, dict) else {}
                    sid = ref.get("source_id")
                    if sid not in source_kind:
                        out.err("E-REF", f"{dp}/source_refs", f"nguồn \"{sid}\" không tồn tại")
                    _text(out, "source_ref.locator", ref.get("locator"), f"{dp}/source_refs/{sid}/locator")
    frag = loc.get("fragment")
    if isinstance(frag, dict):
        _text(out, "fragment.name", frag.get("name"), f"{lp}/fragment/name")
        _text(out, "fragment.description", frag.get("description"), f"{lp}/fragment/description")


def _check_appearance(out: _Out, look, path: str) -> None:
    """Optional npc.appearance: an object whose keys and values come from limits.NPC_APPEARANCE."""
    if not isinstance(look, dict):
        out.err("E-LIMITS", path, "appearance phải là object")
        return
    for key, value in look.items():
        allowed = limits.NPC_APPEARANCE.get(key)
        if allowed is None:
            out.err("E-LIMITS", f"{path}/{key}", f"khóa \"{key}\" không thuộc {tuple(limits.NPC_APPEARANCE)}")
        elif value not in allowed:
            out.err("E-LIMITS", f"{path}/{key}", f"giá trị {value!r} không thuộc {allowed}")


def _check_event(out: _Out, ev: dict, ep: str, loc_ids: set, source_kind: dict, character_ids: set) -> None:
    for key in ("date_label", "title", "summary", "source_note"):
        _text(out, f"event.{key}", ev.get(key), f"{ep}/{key}")
    _range(out, "year", ev.get("year"), f"{ep}/year")
    if not _is_int(ev.get("sort_key")):
        out.err("E-RANGE", f"{ep}/sort_key", "sort_key phải là số nguyên")
    lid = ev.get("location_id")
    if lid is not None and lid not in loc_ids:
        out.err("E-REF", f"{ep}/location_id", f"\"{lid}\" không phải địa điểm của chương này")
    chars = ev.get("character_ids")
    if _list(out, "event.character_ids", chars, f"{ep}/character_ids"):
        for c in chars:
            if c not in character_ids:
                out.err("E-REF", f"{ep}/character_ids", f"nhân vật \"{c}\" không tồn tại")

    refs = ev.get("sources")
    counted = set()
    if _list(out, "event.sources", refs, f"{ep}/sources"):
        for ref in refs:
            ref = ref if isinstance(ref, dict) else {}
            sid = ref.get("source_id")
            locator = ref.get("locator")
            if sid not in source_kind:
                out.err("E-REF", f"{ep}/sources", f"nguồn \"{sid}\" không tồn tại")
            elif source_kind[sid] != "web":
                counted.add(sid)
            if not isinstance(locator, str) or not locator.strip():
                out.err("E-SOURCES", f"{ep}/sources", f"trích dẫn nguồn \"{sid}\" thiếu vị trí (locator)")
            else:
                _text(out, "source_ref.locator", locator, f"{ep}/sources/{sid}/locator")
    if len(counted) < 2:
        out.err(
            "E-SOURCES",
            f"{ep}/sources",
            f"sự kiện cần ≥2 nguồn khác nhau không thuộc loại web (hiện có {len(counted)})",
        )
    note = ev.get("source_note")
    if ev.get("verified") is True and not (isinstance(note, str) and note.strip()):
        out.err("E-SOURCES", f"{ep}/source_note", "sự kiện đã kiểm chứng (verified) phải có source_note")
    if ev.get("verified") is not True:
        out.warn("W-UNVERIFIED", f"{ep}/verified", "sự kiện chưa được đối chiếu với ấn bản được dẫn")
    if not (isinstance(note, str) and note.strip()):
        out.warn("W-SOURCE-NOTE", f"{ep}/source_note", "source_note đang trống")


def _check_question(out: _Out, q: dict, qp: str) -> None:
    for key in ("prompt", "hint", "explanation"):
        _text(out, f"question.{key}", q.get(key), f"{qp}/{key}")
    _range(out, "difficulty", q.get("difficulty"), f"{qp}/difficulty")
    if "position" in q:
        _range(out, "position", q.get("position"), f"{qp}/position")
    options = q.get("options")
    if not isinstance(options, list):
        out.err("E-QUESTION", f"{qp}/options", "options phải là danh sách")
        return
    for i, opt in enumerate(options):
        _text(out, "question.option", opt, f"{qp}/options/{i}")
    normalized = [unicodedata.normalize("NFC", o).strip() for o in options if isinstance(o, str)]
    if len(set(normalized)) != len(options):
        out.err("E-QUESTION", f"{qp}/options", "các phương án phải khác nhau (sau NFC + bỏ khoảng trắng)")
    qtype = q.get("type")
    answer = q.get("answer")
    n = len(options)
    if qtype == "mcq":
        lo, hi = limits.LISTS["question.options.mcq"]
        if not lo <= n <= hi:
            out.err("E-QUESTION", f"{qp}/options", f"câu trắc nghiệm cần đúng {lo} phương án (hiện có {n})")
        if not _is_int(answer) or not 0 <= answer < n:
            out.err("E-QUESTION", f"{qp}/answer", f"answer phải là chỉ số trong [0, {n})")
    elif qtype == "order":
        lo, hi = limits.LISTS["question.options.order"]
        if not lo <= n <= hi:
            out.err("E-QUESTION", f"{qp}/options", f"câu sắp xếp cần {lo}–{hi} phương án (hiện có {n})")
        if not (
            isinstance(answer, list)
            and all(_is_int(a) for a in answer)
            and sorted(answer) == list(range(n))
        ):
            out.err("E-QUESTION", f"{qp}/answer", f"answer phải là một hoán vị của 0..{n - 1}")
    else:
        out.err("E-QUESTION", f"{qp}/type", "type phải là \"mcq\" hoặc \"order\"")


def _check_unlock(out: _Out, cp: str, locations: list, loc_ids: set) -> None:
    graph = {}
    for loc in locations:
        reqs = loc.get("unlock_requires")
        graph[loc.get("id")] = [r for r in reqs if r in loc_ids] if isinstance(reqs, list) else []
    if locations and not any(not graph[loc.get("id")] for loc in locations):
        out.err("E-UNLOCK", f"{cp}/locations", "cần ≥1 địa điểm không yêu cầu mở khóa (unlock_requires rỗng)")
    state: dict = {}  # 1 = visiting, 2 = done
    reported = set()

    def visit(node) -> None:
        state[node] = 1
        for nxt in graph.get(node, []):
            if state.get(nxt) == 1:
                if node not in reported:
                    reported.add(node)
                    out.err("E-UNLOCK", f"{cp}/locations/{node}/unlock_requires", "unlock_requires tạo thành vòng lặp")
            elif state.get(nxt) is None:
                visit(nxt)
        state[node] = 2

    for loc in locations:
        if state.get(loc.get("id")) is None:
            visit(loc.get("id"))


def _check_image_text(out: _Out, key: str, value, path: str) -> None:
    lo, hi = limits.IMAGE_TEXT[key]
    if not isinstance(value, str):
        out.err("E-LIMITS", path, "phải là chuỗi")
    elif not lo <= len(value) <= hi:
        out.err("E-LIMITS", path, f"độ dài {len(value)} ngoài khoảng {lo}–{hi} ký tự")


# --------------------------------------------------------------------------- images (images.json)


def load_images_file(data_dir) -> tuple[dict | None, list[Issue]]:
    """Load data/images.json and run its JSON Schema. A missing file is not an error: (None, [])."""
    path = Path(data_dir) / "images.json"
    if not path.exists():
        return None, []
    issues: list[Issue] = []
    doc = _load_json(path, "images.json", issues)
    if doc is None:
        return None, issues
    issues += schema_issues(doc, "imagesFile", "images.json")
    return doc, issues


def validate_images(doc, characters, chapters, assets_dir=None) -> list[Issue]:
    """Semantic rules of the image manifest. Only data/validate.py and data/build_bundle.py run them
    (never the seed): image files are game build assets, not server content.

    `assets_dir` (game/assets/img) enables the file-exists and size-budget checks."""
    out = _Out()
    images = [x for x in (doc or {}).get("images") or [] if isinstance(x, dict)]
    character_ids = {c.get("id") for c in characters or [] if isinstance(c, dict)}
    doc_counts: dict = {}
    event_ids: set = set()
    for ch in chapters or []:
        if not isinstance(ch, dict):
            continue
        for loc in ch.get("locations") or []:
            if isinstance(loc, dict):
                docs = loc.get("documents")
                doc_counts[loc.get("id")] = len(docs) if isinstance(docs, list) else 0
        event_ids |= {e.get("id") for e in ch.get("events") or [] if isinstance(e, dict)}
    known = {"character": character_ids, "location": set(doc_counts), "event": event_ids}

    seen_ids: set = set()
    seen_files: set = set()
    claimed: dict = {}
    total = 0
    unclear_total = 0
    root = Path(assets_dir) if assets_dir is not None else None
    for img in images:
        iid = img.get("id")
        ip = f"images/{iid}"
        if iid in seen_ids:
            out.err("E-ID-UNIQUE", ip, f"id ảnh \"{iid}\" bị trùng")
        seen_ids.add(iid)
        file = img.get("file")
        if file in seen_files:
            out.err("E-ID-UNIQUE", f"{ip}/file", f"tệp \"{file}\" đã được dùng bởi ảnh khác")
        seen_files.add(file)

        lic = img.get("license")
        unclear = lic == limits.IMAGE_UNKNOWN_LICENSE
        if unclear:
            out.warn(
                "W-UNLICENSED-IMAGE",
                f"{ip}/license",
                f"ảnh chưa rõ giấy phép (nguồn: {img.get('site_name')}), chỉ dùng cho mục đích học tập phi thương mại; "
                "gỡ bằng python game/tools/remove_unclear_images.py",
            )
        elif lic not in limits.IMAGE_LICENSES:
            out.err("E-IMAGE-LICENSE", f"{ip}/license", f"giấy phép {lic!r} không thuộc {limits.IMAGE_LICENSES}")
        elif lic.startswith("CC BY"):
            url = img.get("license_url")
            if not (isinstance(url, str) and url.startswith(limits.IMAGE_CC_LICENSE_URL_PREFIX)):
                out.err(
                    "E-IMAGE-LICENSE",
                    f"{ip}/license_url",
                    f"giấy phép {lic} cần license_url bắt đầu bằng \"{limits.IMAGE_CC_LICENSE_URL_PREFIX}\"",
                )

        if unclear:
            text_keys = ("title", "author", "modifications", "site_name", "note")
            url_keys = ("source_page_url", "original_url")
        else:
            text_keys = ("title", "author", "modifications", "commons_title")
            url_keys = ("commons_page_url", "original_url")
        for key in text_keys:
            _check_image_text(out, f"image.{key}", img.get(key), f"{ip}/{key}")
        for key in url_keys:
            _check_image_text(out, "image.url", img.get(key), f"{ip}/{key}")
        if img.get("license_url") is not None:
            _check_image_text(out, "image.url", img.get("license_url"), f"{ip}/license_url")
        _nfc(out, img, ip)

        file_dir = file.split("/", 1)[0] if isinstance(file, str) else None
        for n, subj in enumerate(img.get("subjects") or []):
            if not isinstance(subj, dict):
                continue
            kind, sid, role, di = subj.get("kind"), subj.get("id"), subj.get("role"), subj.get("doc_index")
            sp = f"{ip}/subjects/{n}"
            if kind not in limits.IMAGE_ROLES:
                out.err("E-IMAGE-REF", sp, f"kind {kind!r} không hợp lệ")
                continue
            if sid not in known[kind]:
                out.err("E-IMAGE-REF", sp, f"{kind} \"{sid}\" không tồn tại")
            if role not in limits.IMAGE_ROLES[kind]:
                out.err("E-IMAGE-REF", sp, f"vai trò {role!r} không dùng được cho {kind}")
            elif file_dir != limits.IMAGE_ROLE_DIR[role]:
                out.err("E-IMAGE-REF", f"{ip}/file", f"ảnh vai trò {role} phải nằm trong {limits.IMAGE_ROLE_DIR[role]}/")
            if role == "document":
                if not _is_int(di):
                    out.err("E-IMAGE-REF", sp, "vai trò document cần doc_index là số nguyên")
                elif sid in doc_counts and not 0 <= di < doc_counts[sid]:
                    out.err("E-IMAGE-REF", sp, f"doc_index {di} ngoài khoảng [0, {doc_counts[sid]}) của địa điểm")
            elif di is not None:
                out.err("E-IMAGE-REF", sp, "doc_index chỉ dùng cho vai trò document (phải là null)")
            key = (kind, sid, role, di)
            if key in claimed:
                out.err("E-IMAGE-DUP", sp, f"{kind} \"{sid}\" ({role}) đã có ảnh \"{claimed[key]}\"")
            else:
                claimed[key] = iid

        if root is not None and isinstance(file, str):
            path = root / file
            if not path.is_file():
                out.err("E-IMAGE-FILE", f"{ip}/file", f"không tìm thấy tệp {file} trong {root.as_posix()}")
            else:
                size = path.stat().st_size
                total += size
                if unclear:
                    unclear_total += size
                cap = limits.IMAGE_MAX_BYTES.get(file_dir)
                if cap is not None and size > cap:
                    out.warn("W-IMAGE-SIZE", f"{ip}/file", f"{file} nặng {size} byte (> {cap})")
    if root is not None:
        if total > limits.IMAGE_BUDGET_BYTES:
            out.err("E-IMAGE-BUDGET", "images", f"tổng dung lượng ảnh {total} byte > {limits.IMAGE_BUDGET_BYTES}")
        elif total > limits.IMAGE_BUDGET_WARN_BYTES:
            out.warn("W-IMAGE-BUDGET", "images", f"tổng dung lượng ảnh {total} byte > {limits.IMAGE_BUDGET_WARN_BYTES}")
        if unclear_total > limits.IMAGE_UNCLEAR_BUDGET_BYTES:
            out.err(
                "E-IMAGE-BUDGET",
                "images/unclear",
                f"tổng dung lượng ảnh chưa rõ giấy phép {unclear_total} byte > {limits.IMAGE_UNCLEAR_BUDGET_BYTES}",
            )
    return list(dict.fromkeys(out.issues))


def _check_map(out: _Out, cp: str, locations: list, map_geo) -> None:
    projection = map_geo.get("projection") if isinstance(map_geo, dict) else None
    rings = _land_rings(map_geo)
    if not _valid_projection(projection) or rings is None:
        out.err("E-MAP", "map/projection", "không kiểm tra được vị trí: bản đồ thiếu projection hoặc mainland hợp lệ")
        return
    px_rings = [[project(projection, p[0], p[1]) for p in ring] for ring in rings]
    nodes = []
    for loc in locations:
        lp = f"{cp}/locations/{loc.get('id')}"
        lon, lat, off = loc.get("lon"), loc.get("lat"), loc.get("map_offset")
        if not (_is_number(lon) and _is_number(lat)):
            continue
        if not (isinstance(off, list) and len(off) == 2 and all(_is_number(v) for v in off)):
            off = [0, 0]
        dist_deg = _land_distance(lon, lat, rings)
        if dist_deg > COAST_TOLERANCE_DEG:
            out.err(
                "E-MAP",
                lp,
                f"điểm ({lon}, {lat}) không nằm trên đất liền/đảo đi được và cách bờ {dist_deg:.2f}° "
                f"(> {COAST_TOLERANCE_DEG}°)",
            )
        x, y = project(projection, lon, lat)
        x, y = x + off[0], y + off[1]
        dist_px = _land_distance(x, y, px_rings)
        if dist_px > NODE_LAND_TOLERANCE_PX:
            out.err(
                "E-MAP",
                f"{lp}/map_offset",
                f"vị trí nút sau map_offset cách đất liền {dist_px:.0f} px (> {NODE_LAND_TOLERANCE_PX} px)",
            )
        nodes.append((loc.get("id"), x, y))
    for i, (aid, ax, ay) in enumerate(nodes):
        for bid, bx, by in nodes[i + 1:]:
            d = math.hypot(ax - bx, ay - by)
            if d < NODE_MIN_DISTANCE_PX:
                out.err(
                    "E-MAP",
                    f"{cp}/locations/{bid}/map_offset",
                    f"cách \"{aid}\" {d:.0f} px (< {NODE_MIN_DISTANCE_PX} px); hãy chỉnh map_offset",
                )
