"""Admin content CRUD and import (§B6.7, AC 18, AC 19, M1, M6, M7)."""

from __future__ import annotations

import copy
import json

import pytest

from conftest import DATA_DIR, ApiClient, login_admin, register

CH2 = "ch2_nguyen_mong_3"
EXTRA = "ev_1288_test_extra"


@pytest.fixture
def admin(client):
    login_admin(client)
    return client


def event_body(**kw) -> dict:
    body = {
        "id": EXTRA,
        "chapter_id": CH2,
        "revealed_by_location_id": "l2_thang_long",
        "location_id": "l2_thang_long",
        "year": 1288,
        "sort_key": 128850,
        "date_label": "Đầu năm 1288",
        "title": "Sự kiện thử nghiệm của quản trị",
        "summary": "Một sự kiện phụ chỉ dùng cho kiểm thử.",
        "character_ids": ["thoat_hoan", "o_ma_nhi"],
        "in_timeline": False,
        "sources": [
            {"source_id": "dvsktt", "locator": "Bản kỷ, quyển V"},
            {"source_id": "cmvstgcm", "locator": "Chính biên, quyển 8"},
        ],
        "source_note": "",
        "verified": False,
    }
    body.update(kw)
    return body


def question_body(**kw) -> dict:
    body = {
        "id": "q2_test_extra",
        "chapter_id": CH2,
        "location_id": None,
        "event_id": "ev_1287_van_don",
        "type": "mcq",
        "prompt": "Câu hỏi ôn tập thử nghiệm?",
        "options": ["Phương án A", "Phương án B", "Phương án C", "Phương án D"],
        "answer": 1,
        "hint": "Gợi ý thử nghiệm",
        "explanation": "Giải thích thử nghiệm",
        "difficulty": 1,
        "position": 0,
    }
    body.update(kw)
    return body


def _etag(client) -> str:
    return client.get("/api/content/bundle").headers["etag"]


def _issue_paths(resp) -> list[str]:
    return [i["path"] for i in resp.json()["error"]["details"]["issues"]]


def test_event_create_update_delete(admin):
    before = _etag(admin)
    resp = admin.post("/api/admin/events", json=event_body())
    assert resp.status_code == 201, resp.text
    created = resp.json()
    assert created["chapter_id"] == CH2 and created["character_ids"] == ["thoat_hoan", "o_ma_nhi"]
    after_create = _etag(admin)
    assert after_create != before
    assert len(admin.get("/api/admin/events", params={"chapter_id": CH2}).json()) == 11
    ch2 = admin.get(f"/api/content/chapters/{CH2}").json()
    assert ch2["event_count"] == 11
    assert EXTRA in next(loc for loc in ch2["locations"] if loc["id"] == "l2_thang_long")["reveals_event_ids"]

    resp = admin.put(f"/api/admin/events/{EXTRA}", json=event_body(title="Đã sửa tiêu đề", character_ids=["o_ma_nhi"]))
    assert resp.status_code == 200 and resp.json()["title"] == "Đã sửa tiêu đề"
    assert admin.get(f"/api/admin/events/{EXTRA}").json()["character_ids"] == ["o_ma_nhi"]
    assert _etag(admin) != after_create

    assert admin.delete(f"/api/admin/events/{EXTRA}").status_code == 204
    assert admin.get(f"/api/admin/events/{EXTRA}").status_code == 404
    assert _etag(admin) == before  # back to the seeded content


def test_character_ids_order_preserved(admin):
    admin.post("/api/admin/events", json=event_body(character_ids=["tran_hung_dao", "thoat_hoan", "o_ma_nhi"]))
    ev = admin.get(f"/api/admin/events/{EXTRA}").json()
    assert ev["character_ids"] == ["tran_hung_dao", "thoat_hoan", "o_ma_nhi"]
    bundle_ev = next(e for e in admin.get("/api/content/events").json() if e["id"] == EXTRA)
    assert bundle_ev["character_ids"] == ["tran_hung_dao", "thoat_hoan", "o_ma_nhi"]


@pytest.mark.parametrize(
    "sources",
    [
        [{"source_id": "dvsktt", "locator": "Bản kỷ, quyển V"}],
        [{"source_id": "dvsktt", "locator": "Bản kỷ, quyển V"}, {"source_id": "wiki_vi", "locator": "Bài Trận Bạch Đằng"}],
    ],
    ids=["one_source", "one_non_web"],
)
def test_insufficient_sources_content_invalid(admin, sources):
    resp = admin.post("/api/admin/events", json=event_body(sources=sources))
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "content_invalid"
    assert f"chapters/{CH2}/events/{EXTRA}/sources" in _issue_paths(resp)
    assert admin.get(f"/api/admin/events/{EXTRA}").status_code == 404  # nothing written


def test_missing_nullable_key_is_validation_error(admin):
    body = event_body()
    del body["location_id"]
    resp = admin.post("/api/admin/events", json=body)
    assert resp.status_code == 422 and resp.json()["error"]["code"] == "validation_error"


def test_over_long_text_is_422_not_500(admin):
    resp = admin.post("/api/admin/events", json=event_body(date_label="x" * 61))
    assert resp.status_code == 422
    resp = admin.post("/api/admin/events", json=event_body(sources=[
        {"source_id": "dvsktt", "locator": "y" * 201}, {"source_id": "cmvstgcm", "locator": "ok"}]))
    assert resp.status_code == 422


def test_event_id_and_chapter_rules(admin):
    assert admin.post("/api/admin/events", json=event_body(id="ev_1287_van_don")).status_code == 409
    resp = admin.post("/api/admin/events", json=event_body(chapter_id="ch9_khong_co"))
    assert resp.status_code == 404
    admin.post("/api/admin/events", json=event_body())
    resp = admin.put(f"/api/admin/events/{EXTRA}", json=event_body(id="ev_khac_ma"))
    assert resp.status_code == 422 and resp.json()["error"]["code"] == "id_mismatch"
    resp = admin.put(f"/api/admin/events/{EXTRA}", json=event_body(chapter_id="ch1_bach_dang_938"))
    assert resp.status_code == 422 and resp.json()["error"]["code"] == "chapter_change_forbidden"
    assert admin.put("/api/admin/events/ev_khong_co", json=event_body(id="ev_khong_co")).status_code == 404


def test_delete_timeline_event_would_invalidate_chapter(admin):
    resp = admin.delete("/api/admin/events/ev_1288_thoat_hoan_rut")
    assert resp.status_code == 422 and resp.json()["error"]["code"] == "content_invalid"
    assert any(p.startswith(f"chapters/{CH2}") for p in _issue_paths(resp))
    assert admin.get("/api/admin/events/ev_1288_thoat_hoan_rut").status_code == 200


def test_delete_referenced_event_409(admin):
    resp = admin.delete("/api/admin/events/ev_1287_van_don")
    assert resp.status_code == 409
    err = resp.json()["error"]
    assert err["code"] == "event_in_use" and err["details"] == {"question_ids": ["q2_van_don_chi_huy"]}


def test_question_crud_and_review_cascade(admin):
    resp = admin.post("/api/admin/questions", json=question_body())
    assert resp.status_code == 201, resp.text
    assert resp.json()["position"] == 0 and resp.json()["chapter_id"] == CH2
    assert admin.post("/api/admin/questions", json=question_body()).status_code == 409
    resp = admin.put("/api/admin/questions/q2_test_extra", json=question_body(prompt="Câu hỏi đã sửa?", answer=2))
    assert resp.status_code == 200 and resp.json()["answer"] == 2
    assert admin.get("/api/admin/questions/q2_test_extra").json()["prompt"] == "Câu hỏi đã sửa?"
    assert len(admin.get("/api/admin/questions", params={"chapter_id": CH2}).json()) == 7

    player = ApiClient(admin.app)
    register(player, "reviewer")
    player.put("/api/progress/review", json={"session": 1, "items": [
        {"question_id": "q2_test_extra", "box": 1, "last_seen_session": 1, "wrong_count": 1},
        {"question_id": "q2_lang_son_chu_tuong", "box": 1, "last_seen_session": 1, "wrong_count": 1},
    ]})
    assert admin.delete("/api/admin/questions/q2_test_extra").status_code == 204
    items = player.get("/api/progress").json()["review"]["items"]
    assert [i["question_id"] for i in items] == ["q2_lang_son_chu_tuong"]
    assert admin.delete("/api/admin/questions/q2_test_extra").status_code == 404


def test_delete_last_question_of_location_422(admin):
    resp = admin.delete("/api/admin/questions/q2_lang_son_chu_tuong")
    assert resp.status_code == 422 and resp.json()["error"]["code"] == "content_invalid"
    assert f"chapters/{CH2}/locations/l2_lang_son" in _issue_paths(resp)


def test_mcq_three_options_rejected(admin):
    body = question_body(id="q2_test_three", options=["Một", "Hai", "Ba"], answer=0)
    resp = admin.post("/api/admin/questions", json=body)
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "content_invalid"
    assert f"chapters/{CH2}/questions/q2_test_three/options" in _issue_paths(resp)
    two = admin.post("/api/admin/questions", json=question_body(id="q2_test_two", options=["Một", "Hai"]))
    assert two.status_code == 422 and two.json()["error"]["code"] == "validation_error"


def test_order_question_and_duplicate_options(admin):
    ok = admin.post("/api/admin/questions", json=question_body(
        id="q2_test_order", type="order", options=["Một", "Hai", "Ba"], answer=[2, 0, 1]))
    assert ok.status_code == 201, ok.text
    dup = admin.post("/api/admin/questions", json=question_body(
        id="q2_test_dup", options=["Một", "Hai", "Một", "Bốn"]))
    assert dup.status_code == 422 and dup.json()["error"]["code"] == "content_invalid"


# ------------------------------------------------------------------ import


def _ch2_import() -> dict:
    doc = json.loads((DATA_DIR / "chapters" / f"{CH2}.json").read_text(encoding="utf-8"))
    return {"schema_version": 1, "chapter": doc["chapter"], "sources": [], "characters": []}


def _extra_file_event() -> dict:
    ev = event_body()
    del ev["chapter_id"]
    return ev


def test_import_dry_run_changes_nothing(admin):
    body = _ch2_import()
    body["chapter"]["events"].append(_extra_file_event())
    body["chapter"]["title"] = "Tiêu đề chương mới"
    before = _etag(admin)
    resp = admin.post("/api/admin/import", params={"dry_run": "true"}, json=body)
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["dry_run"] is True and data["chapter_id"] == CH2
    assert data["created"]["events"] == 1 and data["updated"]["chapters"] == 1
    assert data["deleted"] == {"locations": 0, "events": 0, "questions": 0}
    assert all(i["level"] == "warning" for i in data["issues"])
    assert _etag(admin) == before
    assert len(admin.get("/api/admin/events", params={"chapter_id": CH2}).json()) == 10


def test_import_replaces_child_set_and_keeps_globals(admin):
    body = _ch2_import()
    body["chapter"]["events"].append(_extra_file_event())
    sources = json.loads((DATA_DIR / "sources.json").read_text(encoding="utf-8"))["sources"]
    wiki = copy.deepcopy(next(s for s in sources if s["id"] == "wiki_vi"))
    wiki["note"] = "Ghi chú cập nhật qua nhập tệp"
    body["sources"] = [wiki]
    resp = admin.post("/api/admin/import", json=body)
    assert resp.status_code == 200, resp.text
    assert resp.json()["created"]["events"] == 1 and resp.json()["updated"]["sources"] == 1
    assert len(admin.get("/api/admin/events", params={"chapter_id": CH2}).json()) == 11
    src = {s["id"]: s for s in admin.get("/api/content/sources").json()}
    assert src["wiki_vi"]["note"] == "Ghi chú cập nhật qua nhập tệp" and len(src) == len(sources)

    resp = admin.post("/api/admin/import", json=_ch2_import())  # the original file: extra event removed
    assert resp.status_code == 200
    assert resp.json()["deleted"]["events"] == 1
    assert len(admin.get("/api/content/sources").json()) == len(sources)  # never deleted
    assert admin.get(f"/api/admin/events/{EXTRA}").status_code == 404


def test_import_id_of_other_chapter_rejected(admin):
    body = _ch2_import()
    stolen = _extra_file_event()
    stolen["id"] = "ev_931_duong_dinh_nghe"  # belongs to chapter 1
    body["chapter"]["events"].append(stolen)
    resp = admin.post("/api/admin/import", json=body)
    assert resp.status_code == 422 and resp.json()["error"]["code"] == "content_invalid"
    messages = [i["message"] for i in resp.json()["error"]["details"]["issues"]]
    assert any(m.startswith("E-ID-UNIQUE") for m in messages)


def test_import_structural_errors(admin):
    body = _ch2_import()
    del body["chapter"]["locations"][0]["map_offset"]
    resp = admin.post("/api/admin/import", json=body)
    assert resp.status_code == 422 and resp.json()["error"]["code"] == "validation_error"
    missing = _ch2_import()
    del missing["characters"]  # N6: required, may be []
    assert admin.post("/api/admin/import", json=missing).status_code == 422
