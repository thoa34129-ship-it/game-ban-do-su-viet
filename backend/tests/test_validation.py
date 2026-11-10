"""Tests for the shared content validator (backend/app/content/validation.py, §B9.3, §B15).

Every semantic rule is triggered on a minimally mutated copy of the shipped /data content.
"""

from __future__ import annotations

import copy
import json
import os
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path

import pytest

from app.content import limits
from app.content.schema_gen import build_schema
from app.content.validation import (
    ANCHORS,
    schema_issues,
    validate_content,
    validate_files,
    validate_map,
)

REPO = Path(__file__).resolve().parents[2]
DATA_DIR = REPO / "data"
BACKEND_DIR = REPO / "backend"

CH1, CH2, CH3 = "ch1_bach_dang_938", "ch2_nguyen_mong_3", "ch3_lam_son"


@pytest.fixture(scope="module")
def shipped():
    files = validate_files(DATA_DIR)
    assert not files.has_errors, files.issues
    return files


@pytest.fixture()
def content(shipped):
    """A deep copy of the shipped content: {sources, characters, chapters (by id), map}."""
    return {
        "sources": copy.deepcopy(shipped.sources),
        "characters": copy.deepcopy(shipped.characters),
        "chapters": {c["id"]: copy.deepcopy(c) for c in shipped.chapters},
        "map": copy.deepcopy(shipped.map_geo),
    }


def run(content, mode="cli"):
    return validate_content(
        content["sources"], content["characters"], list(content["chapters"].values()), content["map"], mode=mode
    )


def errors(issues):
    return [i for i in issues if i.level == "error"]


def has_error(issues, code, path):
    return any(i.level == "error" and i.message.startswith(code + ":") and i.path == path for i in issues)


def find(items, item_id):
    return next(x for x in items if x["id"] == item_id)


def event(content, cid, eid):
    return find(content["chapters"][cid]["events"], eid)


def location(content, cid, lid):
    return find(content["chapters"][cid]["locations"], lid)


def question(content, cid, qid):
    return find(content["chapters"][cid]["questions"], qid)


# --------------------------------------------------------------------------- shipped data


def test_shipped_data_has_no_errors(shipped):
    assert validate_map(shipped.map_geo) == []
    issues = validate_content(shipped.sources, shipped.characters, shipped.chapters, shipped.map_geo, mode="cli")
    assert errors(issues) == []
    assert {i.message.split(":")[0] for i in issues} <= {"W-UNVERIFIED"}


def test_shipped_events_have_two_non_web_sources_and_notes(shipped):
    kinds = {s["id"]: s["kind"] for s in shipped.sources}
    for ch in shipped.chapters:
        for ev in ch["events"]:
            non_web = {r["source_id"] for r in ev["sources"] if kinds[r["source_id"]] != "web"}
            assert len(non_web) >= 2, ev["id"]
            assert ev["verified"] is False
            assert "https://" in ev["source_note"], ev["id"]


def test_schema_up_to_date():
    expected = json.dumps(build_schema(), indent=2, ensure_ascii=False) + "\n"
    assert (DATA_DIR / "schema" / "content.schema.json").read_text(encoding="utf-8") == expected


def test_content_package_imports_without_env(tmp_path):
    code = (
        "import sys; sys.path.insert(0, sys.argv[1]);"
        "import app.content.validation, app.content.bundle;"
        "bad = [m for m in ('app.config', 'app.db', 'app.main', 'sqlalchemy', 'fastapi') if m in sys.modules];"
        "print(bad); sys.exit(1 if bad else 0)"
    )
    env = {k: os.environ[k] for k in ("SYSTEMROOT", "PATH") if k in os.environ}
    proc = subprocess.run(
        [sys.executable, "-c", code, str(BACKEND_DIR)], cwd=tmp_path, env=env, capture_output=True, text=True
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr


# --------------------------------------------------------------------------- E-ID-UNIQUE


def test_duplicate_event_id(content):
    event(content, CH2, "ev_1287_van_don")["id"] = "ev_931_duong_dinh_nghe"
    issues = run(content)
    assert has_error(issues, "E-ID-UNIQUE", f"chapters/{CH2}/events/ev_931_duong_dinh_nghe")


def test_fragment_id_collides_with_location_id(content):
    location(content, CH1, "l1_co_loa")["fragment"]["id"] = "l1_dai_la"
    issues = run(content)
    assert has_error(issues, "E-ID-UNIQUE", f"chapters/{CH1}/locations/l1_co_loa/fragment")


# --------------------------------------------------------------------------- E-REF


def test_unknown_character_reference(content):
    event(content, CH1, "ev_939_xung_vuong")["character_ids"] = ["khong_ton_tai"]
    issues = run(content)
    assert has_error(issues, "E-REF", f"chapters/{CH1}/events/ev_939_xung_vuong/character_ids")


def test_question_location_from_other_chapter(content):
    question(content, CH1, "q1_co_loa_kinh_do")["location_id"] = "l2_thang_long"
    issues = run(content)
    assert has_error(issues, "E-REF", f"chapters/{CH1}/questions/q1_co_loa_kinh_do/location_id")


def test_unlock_requires_unknown_location(content):
    location(content, CH1, "l1_co_loa")["unlock_requires"] = ["l3_lam_son"]
    issues = run(content)
    assert has_error(issues, "E-REF", f"chapters/{CH1}/locations/l1_co_loa/unlock_requires")


# --------------------------------------------------------------------------- E-SOURCES (+N14)


def test_single_source_event(content):
    ev = event(content, CH1, "ev_937_kieu_cong_tien")
    ev["sources"] = ev["sources"][:1]
    issues = run(content)
    assert has_error(issues, "E-SOURCES", f"chapters/{CH1}/events/ev_937_kieu_cong_tien/sources")


def test_web_source_does_not_count(content):
    ev = event(content, CH1, "ev_937_kieu_cong_tien")
    ev["sources"] = [ev["sources"][0], {"source_id": "wiki_vi", "locator": "https://vi.wikipedia.org/wiki/X"}]
    issues = run(content)
    assert has_error(issues, "E-SOURCES", f"chapters/{CH1}/events/ev_937_kieu_cong_tien/sources")


def test_empty_locator(content):
    event(content, CH1, "ev_937_kieu_cong_tien")["sources"][0]["locator"] = "   "
    issues = run(content)
    assert has_error(issues, "E-SOURCES", f"chapters/{CH1}/events/ev_937_kieu_cong_tien/sources")


def test_verified_requires_source_note(content):
    ev = event(content, CH2, "ev_1287_van_don")
    ev["verified"] = True
    ev["source_note"] = "  "
    issues = run(content)
    assert has_error(issues, "E-SOURCES", f"chapters/{CH2}/events/ev_1287_van_don/source_note")


# --------------------------------------------------------------------------- E-CHRONO (+N7)


def test_sort_key_must_match_year(content):
    event(content, CH1, "ev_939_xung_vuong")["sort_key"] = 93800
    issues = run(content)
    assert has_error(issues, "E-CHRONO", f"chapters/{CH1}/events/ev_939_xung_vuong/sort_key")


def test_event_year_outside_chapter_range(content):
    ev = event(content, CH1, "ev_939_xung_vuong")
    ev["year"], ev["sort_key"] = 960, 96000
    issues = run(content)
    assert has_error(issues, "E-CHRONO", f"chapters/{CH1}/events/ev_939_xung_vuong/year")


def test_duplicate_chapter_order(content):
    content["chapters"][CH3]["order"] = 2
    issues = run(content)
    assert has_error(issues, "E-CHRONO", f"chapters/{CH3}/order")
    assert has_error(issues, "E-CHRONO", f"chapters/{CH2}/order")


def test_start_years_non_decreasing(content):
    content["chapters"][CH1]["order"], content["chapters"][CH2]["order"] = 2, 1
    issues = run(content)
    assert has_error(issues, "E-CHRONO", f"chapters/{CH1}/start_year")


# --------------------------------------------------------------------------- E-TIMELINE


def test_too_few_timeline_events(content):
    for ev in content["chapters"][CH1]["events"][2:]:
        ev["in_timeline"] = False
    issues = run(content)
    assert has_error(issues, "E-TIMELINE", f"chapters/{CH1}/events")


# --------------------------------------------------------------------------- E-UNLOCK


def test_unlock_cycle(content):
    location(content, CH1, "l1_dai_la")["unlock_requires"] = ["l1_co_loa"]
    issues = run(content)
    assert any(i.message.startswith("E-UNLOCK:") for i in errors(issues))


def test_unlock_needs_a_root(content):
    location(content, CH1, "l1_dai_la")["unlock_requires"] = ["l1_ai_chau"]
    issues = run(content)
    assert has_error(issues, "E-UNLOCK", f"chapters/{CH1}/locations")


# --------------------------------------------------------------------------- E-QUESTION (+M6)


def test_mcq_answer_out_of_range(content):
    question(content, CH1, "q1_co_loa_kinh_do")["answer"] = 4
    issues = run(content)
    assert has_error(issues, "E-QUESTION", f"chapters/{CH1}/questions/q1_co_loa_kinh_do/answer")


def test_order_answer_not_permutation(content):
    question(content, CH1, "q1_bach_dang_thu_tu")["answer"] = [0, 0, 1, 2]
    issues = run(content)
    assert has_error(issues, "E-QUESTION", f"chapters/{CH1}/questions/q1_bach_dang_thu_tu/answer")


def test_mcq_with_three_options(content):
    q = question(content, CH1, "q1_co_loa_kinh_do")
    q["options"] = q["options"][:3]
    issues = run(content)
    assert has_error(issues, "E-QUESTION", f"chapters/{CH1}/questions/q1_co_loa_kinh_do/options")


def test_order_with_six_options(content):
    q = question(content, CH3, "q3_xuong_giang_thu_tu")
    q["options"] = q["options"] + ["Lê Lợi lên ngôi Hoàng đế"]
    q["answer"] = [1, 2, 4, 0, 3, 5]
    issues = run(content)
    assert has_error(issues, "E-QUESTION", f"chapters/{CH3}/questions/q3_xuong_giang_thu_tu/options")


def test_duplicate_options_after_nfc_and_strip(content):
    q = question(content, CH1, "q1_co_loa_kinh_do")
    q["options"][0] = " " + q["options"][2] + " "
    issues = run(content)
    assert has_error(issues, "E-QUESTION", f"chapters/{CH1}/questions/q1_co_loa_kinh_do/options")


def test_location_without_questions(content):
    ch = content["chapters"][CH1]
    ch["questions"] = [q for q in ch["questions"] if q["location_id"] != "l1_co_loa"]
    issues = run(content)
    assert has_error(issues, "E-QUESTION", f"chapters/{CH1}/locations/l1_co_loa")


# --------------------------------------------------------------------------- E-COVERAGE


def test_event_revealed_by_unknown_location(content):
    event(content, CH1, "ev_939_xung_vuong")["revealed_by_location_id"] = "l2_thang_long"
    issues = run(content)
    assert has_error(issues, "E-COVERAGE", f"chapters/{CH1}/events/ev_939_xung_vuong/revealed_by_location_id")
    assert has_error(issues, "E-COVERAGE", f"chapters/{CH1}/locations/l1_co_loa")


# --------------------------------------------------------------------------- E-COUNTS


def test_chapter_with_five_events(content):
    ch = content["chapters"][CH3]
    dropped = (
        "ev_1418_dung_co", "ev_1427_hoi_the_dong_quan", "ev_1428_binh_ngo_dai_cao",
        "ev_1425_tan_binh_thuan_hoa", "ev_1426_ba_dao_ra_bac",
    )
    ch["events"] = [e for e in ch["events"] if e["id"] not in dropped]
    assert len(ch["events"]) == 5
    issues = run(content)
    assert has_error(issues, "E-COUNTS", f"chapters/{CH3}/events")


def test_chapter_with_thirteen_events(content):
    ch = content["chapters"][CH2]
    base = next(e for e in ch["events"] if e["id"] == "ev_1287_van_don")
    for i in range(1, 4):
        extra = copy.deepcopy(base)
        extra["id"] = f"ev_1287_extra_{i}"
        extra["in_timeline"] = False
        ch["events"].append(extra)
    assert len(ch["events"]) == 13
    issues = run(content)
    assert has_error(issues, "E-COUNTS", f"chapters/{CH2}/events")


def test_event_cap_limit(shipped):
    assert limits.CHAPTER_EVENTS == (6, 12)
    assert [len(ch["events"]) for ch in shipped.chapters] == [10, 10, 10]


def test_chapter_with_four_locations(content):
    ch = content["chapters"][CH1]
    ch["locations"] = [loc for loc in ch["locations"] if loc["id"] != "l1_co_loa"]
    issues = run(content)
    assert has_error(issues, "E-COUNTS", f"chapters/{CH1}/locations")


def test_two_chapters_fail_in_cli_but_not_admin(content):
    del content["chapters"][CH3]
    assert has_error(run(content, mode="cli"), "E-COUNTS", "chapters")
    assert errors(run(content, mode="admin")) == []


# --------------------------------------------------------------------------- E-NFC


def test_nfd_string_rejected(content):
    loc = location(content, CH1, "l1_dai_la")
    loc["name"] = unicodedata.normalize("NFD", loc["name"])
    issues = run(content)
    assert has_error(issues, "E-NFC", f"chapters/{CH1}/locations/l1_dai_la/name")


# --------------------------------------------------------------------------- E-MAP (+M2)


def test_location_moved_into_the_sea(content):
    loc = location(content, CH1, "l1_ai_chau")
    loc["lon"], loc["lat"] = 111.0, 13.5
    issues = run(content)
    assert has_error(issues, "E-MAP", f"chapters/{CH1}/locations/l1_ai_chau")


def test_offset_node_far_in_the_sea(content):
    # Mũi Đôi is the easternmost mainland vertex: 60 px further east is open sea.
    loc = location(content, CH1, "l1_ai_chau")
    loc["lon"], loc["lat"] = ANCHORS["mui_doi"]
    loc["map_offset"] = [60, 0]
    issues = run(content)
    assert has_error(issues, "E-MAP", f"chapters/{CH1}/locations/l1_ai_chau/map_offset")
    assert not has_error(issues, "E-MAP", f"chapters/{CH1}/locations/l1_ai_chau")


def test_nodes_too_close(content):
    location(content, CH1, "l1_dai_la")["map_offset"] = [0, 0]
    location(content, CH1, "l1_co_loa")["map_offset"] = [0, 0]
    issues = run(content)
    assert has_error(issues, "E-MAP", f"chapters/{CH1}/locations/l1_co_loa/map_offset")


def test_content_without_projection(content):
    del content["map"]["projection"]
    assert has_error(run(content), "E-MAP", "map/projection")


# --------------------------------------------------------------------------- E-LIMITS / E-RANGE (+M1, M6)


def test_overlong_date_label(content):
    event(content, CH1, "ev_939_xung_vuong")["date_label"] = "x" * 61
    issues = run(content)
    assert has_error(issues, "E-LIMITS", f"chapters/{CH1}/events/ev_939_xung_vuong/date_label")


def test_overlong_locator(content):
    event(content, CH1, "ev_939_xung_vuong")["sources"][0]["locator"] = "x" * 201
    issues = run(content)
    assert has_error(issues, "E-LIMITS", f"chapters/{CH1}/events/ev_939_xung_vuong/sources/dvsktt/locator")


def test_source_url_must_be_https(content):
    find(content["sources"], "wiki_vi")["url"] = "http://vi.wikipedia.org/"
    assert has_error(run(content), "E-LIMITS", "sources/wiki_vi/url")


def test_year_out_of_range(content):
    ev = event(content, CH1, "ev_939_xung_vuong")
    ev["year"], ev["sort_key"] = 2200, 220000
    issues = run(content)
    assert has_error(issues, "E-RANGE", f"chapters/{CH1}/events/ev_939_xung_vuong/year")


def test_offset_out_of_range(content):
    location(content, CH1, "l1_co_loa")["map_offset"] = [61, 0]
    issues = run(content)
    assert has_error(issues, "E-RANGE", f"chapters/{CH1}/locations/l1_co_loa/map_offset/0")


def test_start_year_after_end_year(content):
    content["chapters"][CH1]["end_year"] = 930
    issues = run(content)
    assert has_error(issues, "E-RANGE", f"chapters/{CH1}/end_year")


# --------------------------------------------------------------------------- validate_map


def test_map_moved_anchor(shipped):
    geo = copy.deepcopy(shipped.map_geo)
    alon, alat = ANCHORS["mui_ca_mau"]
    geo["mainland"] = [p for p in geo["mainland"] if abs(p[0] - alon) > 0.3 or abs(p[1] - alat) > 0.3]
    assert len(geo["mainland"]) >= 60
    assert any(i.path == "map/anchors/mui_ca_mau" for i in validate_map(geo))


def test_map_changed_archipelago_label(shipped):
    geo = copy.deepcopy(shipped.map_geo)
    find(geo["archipelagos"], "hoang_sa")["label"] = "Quần đảo Hoàng Sa"
    assert any(i.path == "map/archipelagos/hoang_sa" for i in validate_map(geo))


def test_map_59_vertex_mainland(shipped):
    geo = copy.deepcopy(shipped.map_geo)
    geo["mainland"] = geo["mainland"][:59]
    assert any(i.path == "map/mainland" for i in validate_map(geo))


def test_map_missing_projection(shipped):
    geo = copy.deepcopy(shipped.map_geo)
    del geo["projection"]
    assert any(i.path == "map/projection" for i in validate_map(geo))


def test_map_has_required_labels(shipped):
    texts = {lb["text"] for lb in shipped.map_geo["labels"]}
    labels = {a["id"]: a["label"] for a in shipped.map_geo["archipelagos"]}
    assert "Biển Đông" in texts
    assert labels["hoang_sa"] == "Quần đảo Hoàng Sa (Việt Nam)"
    assert labels["truong_sa"] == "Quần đảo Trường Sa (Việt Nam)"


# --------------------------------------------------------------------------- schema


def test_schema_rejects_missing_map_offset():
    doc = json.loads((DATA_DIR / "chapters" / f"{CH1}.json").read_text(encoding="utf-8"))
    del doc["chapter"]["locations"][0]["map_offset"]
    issues = schema_issues(doc, "chapterFile", f"{CH1}.json")
    assert any(i.path == f"{CH1}.json#/chapter/locations/0" and "map_offset" in i.message for i in issues)


APPEARANCE = {"age": "old", "gender": "male", "headwear": "khan_dong", "hair": "bac", "beard": "dai",
              "outfit": "ao_dai", "outfit_color": "trang_nga", "accessory": "sach"}


def _ch1_doc():
    return json.loads((DATA_DIR / "chapters" / f"{CH1}.json").read_text(encoding="utf-8"))


def test_schema_accepts_npc_with_or_without_appearance():
    doc = _ch1_doc()
    locs = doc["chapter"]["locations"]
    locs[0]["npc"]["appearance"] = dict(APPEARANCE)
    locs[1]["npc"]["appearance"] = {"gender": "female"}  # every key optional
    locs[2]["npc"].pop("appearance", None)  # backward compatible: no appearance at all
    assert schema_issues(doc, "chapterFile", f"{CH1}.json") == []


@pytest.mark.parametrize("look", [
    {"headwear": "mu_bao_hiem"},
    {"age": "baby"},
    {"accessory": "sung"},
    {"eyes": "blue"},
    "old",
])
def test_schema_rejects_invalid_appearance(look):
    doc = _ch1_doc()
    doc["chapter"]["locations"][0]["npc"]["appearance"] = look
    issues = schema_issues(doc, "chapterFile", f"{CH1}.json")
    assert any(i.path.startswith(f"{CH1}.json#/chapter/locations/0/npc") for i in issues), issues


def test_validator_accepts_valid_appearance(content):
    location(content, CH1, "l1_dai_la")["npc"]["appearance"] = dict(APPEARANCE)
    location(content, CH1, "l1_ai_chau")["npc"].pop("appearance", None)
    assert errors(run(content)) == []


def test_validator_rejects_invalid_appearance(content):
    npc = location(content, CH1, "l1_dai_la")["npc"]
    npc["appearance"] = {"headwear": "mu_bao_hiem", "eyes": "blue", "age": "old"}
    issues = run(content)
    base = f"chapters/{CH1}/locations/l1_dai_la/npc/appearance"
    assert has_error(issues, "E-LIMITS", f"{base}/headwear")
    assert has_error(issues, "E-LIMITS", f"{base}/eyes")
    assert not has_error(issues, "E-LIMITS", f"{base}/age")
    npc["appearance"] = ["old"]
    assert has_error(run(content), "E-LIMITS", base)


def test_validate_files_skips_file_with_schema_error(tmp_path):
    data = tmp_path / "data"
    shutil.copytree(DATA_DIR, data, ignore=shutil.ignore_patterns("*.py", "__pycache__"))
    path = data / "chapters" / f"{CH1}.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["chapter"]["events"][3]["year"] = "938"
    path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    files = validate_files(data)
    assert files.has_errors
    assert any(i.path == f"chapters/{CH1}.json#/chapter/events/3/year" for i in files.issues)
    assert CH1 not in {c["id"] for c in files.chapters}


# --------------------------------------------------------------------------- CLI (AC 2)


def _cli(data_dir: Path):
    return subprocess.run(
        [sys.executable, str(DATA_DIR / "validate.py"), "--data-dir", str(data_dir)],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


@pytest.fixture()
def data_copy(tmp_path):
    target = tmp_path / "data"
    shutil.copytree(DATA_DIR, target, ignore=shutil.ignore_patterns("*.py", "__pycache__"))
    return target


def test_cli_ok_on_shipped_data():
    proc = _cli(DATA_DIR)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "ERROR" not in proc.stdout


def test_cli_removed_source_names_event(data_copy):
    path = data_copy / "sources.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["sources"] = [s for s in doc["sources"] if s["id"] != "cmvstgcm"]
    path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    proc = _cli(data_copy)
    assert proc.returncode == 1
    assert f"ERROR chapters/{CH1}/events/ev_937_kieu_cong_tien/sources" in proc.stdout


def test_cli_duplicated_id(data_copy):
    path = data_copy / "chapters" / f"{CH2}.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["chapter"]["events"][1]["id"] = "ev_931_duong_dinh_nghe"
    path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    proc = _cli(data_copy)
    assert proc.returncode == 1
    assert "E-ID-UNIQUE" in proc.stdout
