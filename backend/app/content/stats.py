"""Content report for /data: counts per chapter and the events whose sources fail the rules.

Stdlib only, like the rest of app.content. It runs the same validation calls as `seed.load_data_dir` and
`data/validate.py` (validate_files, then validate_map + validate_content), so no rule is duplicated here;
it only counts and groups the result. Used by `python -m app.cli content-stats` (never opens the DB).
"""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

from .validation import DataFiles, Issue, validate_content, validate_files, validate_map

_EVENT_SOURCE_PATH = re.compile(r"^chapters/(?P<cid>[^/]+)/events/(?P<eid>[^/#]+)/(sources|source_note)")
_SCHEMA_SOURCE_PATH = re.compile(r"#/chapter/events/\d+/sources")

COLUMNS = (
    "Chương",
    "Sự kiện",
    "Dòng TG",
    "Nguồn/sự kiện (min–max, TB)",
    "Nhân vật",
    "Mốc thời gian (năm)",
    "Địa điểm",
    "Câu hỏi",
)


def collect(data_dir) -> tuple[DataFiles, list[Issue]]:
    """Load /data and run every rule; semantic rules only run when the schema passes (as in the seed)."""
    files = validate_files(Path(data_dir))
    issues = list(files.issues)
    if not files.has_errors:
        issues += validate_map(files.map_geo)
        issues += validate_content(files.sources, files.characters, files.chapters, files.map_geo, mode="cli")
    return files, issues


def chapter_rows(chapters) -> list[dict]:
    """One row per chapter (sorted by order) with the counts shown in the report."""
    rows = []
    for ch in sorted(chapters, key=lambda c: c.get("order", 0)):
        events = ch.get("events") or []
        per_event = [len(ev.get("sources") or []) for ev in events]
        characters = {c for ev in events for c in ev.get("character_ids") or []}
        rows.append(
            {
                "id": ch.get("id"),
                "title": ch.get("title"),
                "period": f"{ch.get('start_year')}–{ch.get('end_year')}",
                "events": len(events),
                "timeline_events": sum(1 for ev in events if ev.get("in_timeline") is True),
                "sources_min": min(per_event) if per_event else 0,
                "sources_max": max(per_event) if per_event else 0,
                "sources_avg": round(sum(per_event) / len(per_event), 1) if per_event else 0.0,
                "characters": len(characters),
                "milestones": len({ev.get("year") for ev in events}),
                "locations": len(ch.get("locations") or []),
                "questions": len(ch.get("questions") or []),
            }
        )
    return rows


def _source_label(issue: Issue) -> str | None:
    """"cid / eid" (or the file#pointer of a schema error) when `issue` is an error about event sources."""
    if issue.level != "error":
        return None
    code = issue.message.split(":", 1)[0]
    if code in ("E-SOURCES", "E-REF"):
        m = _EVENT_SOURCE_PATH.match(issue.path)
        if m:
            return f"{m['cid']} / {m['eid']}"
    elif code == "E-SCHEMA" and _SCHEMA_SOURCE_PATH.search(issue.path):
        return issue.path
    return None


def source_problems(issues) -> list[tuple[str, str]]:
    """Errors about event sources: (label, message), label "cid / eid" or the file#pointer of a schema error."""
    return [(label, i.message) for i in issues if (label := _source_label(i)) is not None]


def _width(s: str) -> int:
    return len(unicodedata.normalize("NFC", s))


def _table(header, rows) -> list[str]:
    widths = [max(_width(str(r[i])) for r in [header, *rows]) for i in range(len(header))]

    def line(cells):
        return " | ".join(str(c) + " " * (w - _width(str(c))) for c, w in zip(cells, widths)).rstrip()

    return [line(header), "-+-".join("-" * w for w in widths), *(line(r) for r in rows)]


def format_report(files: DataFiles, issues) -> list[str]:
    rows = chapter_rows(files.chapters)
    total_events = sum(r["events"] for r in rows)
    total_timeline = sum(r["timeline_events"] for r in rows)
    out = [
        f"Nội dung /data: {len(rows)} chương, {total_events} sự kiện ({total_timeline} trên dòng thời gian), "
        f"{len(files.sources)} nguồn, {len(files.characters)} nhân vật",
        "",
    ]
    out += _table(
        COLUMNS,
        [
            (
                r["id"],
                r["events"],
                r["timeline_events"],
                f"{r['sources_min']}–{r['sources_max']}, TB {r['sources_avg']}",
                r["characters"],
                r["milestones"],
                r["locations"],
                r["questions"],
            )
            for r in rows
        ],
    )
    problems = source_problems(issues)
    out += ["", "Sự kiện thiếu nguồn:" + ("" if problems else " không có")]
    out += [f"  - {label}: {msg}" for label, msg in problems]
    others = [i for i in issues if i.level == "error" and _source_label(i) is None]
    if others:
        out += ["", "Lỗi khác:"] + [f"  - {i.path}: {i.message}" for i in others]
    unverified = sum(1 for i in issues if i.message.startswith("W-UNVERIFIED:"))
    out += ["", f"Chưa đối chiếu ấn bản được dẫn (W-UNVERIFIED): {unverified} sự kiện"]
    errors = sum(1 for i in issues if i.level == "error")
    warnings = sum(1 for i in issues if i.level == "warning")
    out.append(f"Tổng kết: {errors} lỗi, {warnings} cảnh báo -> " + ("THẤT BẠI" if errors else "OK"))
    return out
