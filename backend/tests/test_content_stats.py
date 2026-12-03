"""`python -m app.cli content-stats`: counts per chapter and events missing sources, without touching the DB."""

from __future__ import annotations

import json
import shutil

import pytest

from app import cli
from app.content import stats
from conftest import DATA_DIR, make_settings, sqlite_url

CH1, CH2, CH3 = "ch1_bach_dang_938", "ch2_nguyen_mong_3", "ch3_lam_son"


@pytest.fixture()
def data_copy(tmp_path):
    target = tmp_path / "data"
    shutil.copytree(DATA_DIR, target, ignore=shutil.ignore_patterns("*.py", "__pycache__"))
    return target


def _run(tmp_path, capsys, data_dir=DATA_DIR):
    db_file = tmp_path / "unused.db"
    settings = make_settings(sqlite_url(db_file), DATA_DIR=data_dir)
    code = cli.main(["content-stats"], settings=settings)
    out = capsys.readouterr().out
    assert not db_file.exists()  # the report never creates or opens the database
    return code, out


def _edit_chapter(data_dir, name, fn):
    path = data_dir / "chapters" / f"{name}.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    fn(doc["chapter"])
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")


def test_shipped_data_report(tmp_path, capsys):
    code, out = _run(tmp_path, capsys)
    assert code == 0, out
    assert "30 sự kiện" in out and "19 trên dòng thời gian" in out
    lines = out.splitlines()
    for cid in (CH1, CH2, CH3):
        row = next(line for line in lines if line.startswith(cid))
        assert row.split("|")[1].strip() == "10", row
    assert "Sự kiện thiếu nguồn: không có" in out
    assert "Tổng kết: 0 lỗi" in out and out.rstrip().endswith("-> OK")


def test_event_with_one_non_web_source_is_listed(tmp_path, capsys, data_copy):
    def edit(ch):
        ev = next(e for e in ch["events"] if e["id"] == "ev_1288_tran_bach_dang")
        book = next(s for s in ev["sources"] if s["source_id"] == "dvsktt")
        ev["sources"] = [book, {"source_id": "wiki_vi", "locator": "https://vi.wikipedia.org/"}]

    _edit_chapter(data_copy, CH2, edit)
    code, out = _run(tmp_path, capsys, data_copy)
    assert code == 1
    assert f"{CH2} / ev_1288_tran_bach_dang" in out
    assert "Sự kiện thiếu nguồn: không có" not in out


def test_schema_error_on_sources_is_listed(tmp_path, capsys, data_copy):
    def edit(ch):
        ch["events"][0]["sources"] = ch["events"][0]["sources"][:1]

    _edit_chapter(data_copy, CH1, edit)
    code, out = _run(tmp_path, capsys, data_copy)
    assert code == 1
    assert f"chapters/{CH1}.json#/chapter/events/0/sources" in out


def test_chapter_rows_count_milestones():
    files, issues = stats.collect(DATA_DIR)
    assert not [i for i in issues if i.level == "error"]
    rows = {r["id"]: r for r in stats.chapter_rows(files.chapters)}
    assert [r["id"] for r in stats.chapter_rows(files.chapters)] == [CH1, CH2, CH3]
    for ch in files.chapters:
        row = rows[ch["id"]]
        assert row["milestones"] == len({ev["year"] for ev in ch["events"]})
        assert row["events"] == 10 and row["sources_min"] >= 2
    assert rows[CH1]["milestones"] == 4  # 931, 937, 938, 939
    assert [rows[c]["timeline_events"] for c in (CH1, CH2, CH3)] == [6, 5, 8]
