"""Sources list (scenes/sources.py): key N, the quest document / event card overlay, the one-line image caption,
the main menu entry "Nguồn tham khảo" and the full list scene."""

import json

import pygame
import pytest

from core import images as img_mod
from core import input as inp
from core.images import ImageLibrary
from scenes import quest as quest_mod
from scenes.menu import MenuScene
from scenes.quest import DOC_CARD, DOCUMENTS, EVENTS, QuestScene, caption_line, event_blocks
from scenes.review import ReviewScene
from scenes.sources import ABOUT_LINE, SourcesScene, sources_text
from test_scene_smoke import key, make_app, run_frames
from ui import text, theme

CH2 = "ch2_nguyen_mong_3"
WITH_IMAGE = "l2_bach_dang"
WITHOUT_IMAGE = "l2_lang_son"


@pytest.fixture(scope="module")
def screen():
    pygame.init()
    return pygame.display.set_mode((1280, 720))


@pytest.fixture()
def app(screen):
    img_mod.clear_cache()
    return make_app(screen)


def open_quest(app, lid, state=DOCUMENTS):
    app.session.save.ensure_run(CH2)
    app.chapter_id = CH2
    quest = QuestScene(app, CH2, lid)
    app.scenes.reset(MenuScene(app), quest)
    run_frames(app, 2)
    quest._goto(state)
    run_frames(app, 2)
    return quest


def press(app, k):
    run_frames(app, 2, [key(k)])


def texts(blocks):
    return [b[0] for b in blocks]


class DrawSpy:
    """Records every string drawn through ui.text.draw / draw_wrapped."""

    def __init__(self, monkeypatch):
        self.strings = []
        draw, wrapped = text.draw, text.draw_wrapped

        def spy_draw(surf, s, *a, **kw):
            self.strings.append(s)
            return draw(surf, s, *a, **kw)

        def spy_wrapped(surf, s, *a, **kw):
            self.strings.append(s)
            return wrapped(surf, s, *a, **kw)

        monkeypatch.setattr(text, "draw", spy_draw)
        monkeypatch.setattr(text, "draw_wrapped", spy_wrapped)


# --------------------------------------------------------------------------- key binding


def test_n_key_maps_only_to_sources():
    assert inp.KEY_ACTIONS[pygame.K_n] == ("sources",)
    assert [k for k, acts in inp.KEY_ACTIONS.items() if "sources" in acts] == [pygame.K_n]


# --------------------------------------------------------------------------- content


def test_sources_text_lists_everything(app):
    blocks = texts(sources_text(app))
    for src in app.session.content.sources.values():
        assert src.title in blocks
    for rec in app.images.records.values():
        assert rec["title"] in blocks
    assert blocks[-1] == ABOUT_LINE
    assert all(size >= theme.FONT_SMALL for _t, size, _c, _w, _r in sources_text(app))


def test_sources_text_puts_unclear_images_under_their_heading(app, tmp_path):
    entries = [
        {"id": "img_a", "file": "portraits/a.jpg", "title": "Ảnh tự do A", "author": "A", "license": "CC0",
         "subjects": [{"kind": "character", "id": "x", "role": "portrait", "doc_index": None}]},
        {"id": "img_u", "file": "portraits/u.jpg", "title": "Ảnh chưa rõ U", "author": "Không rõ",
         "license": "unknown", "license_status": "unclear", "site_name": "Báo Ví Dụ",
         "source_page_url": "https://bao.example.vn/1",
         "subjects": [{"kind": "character", "id": "y", "role": "portrait", "doc_index": None}]},
    ]
    path = tmp_path / "images.json"
    path.write_text(json.dumps({"schema_version": 1, "images": entries}), encoding="utf-8")
    img_mod._LIBRARY = ImageLibrary(str(path), str(tmp_path), include_unclear=True)
    try:
        blocks = texts(sources_text(app))
        split = blocks.index("Ảnh chưa rõ giấy phép")
        assert "Ảnh tự do A" in blocks[:split]
        assert "Ảnh chưa rõ U" in blocks[split:]
        assert "Trang nguồn: https://bao.example.vn/1" in blocks[split:]
    finally:
        img_mod.clear_cache()


def test_sources_text_with_refs_lists_only_those(app):
    quest = open_quest(app, WITH_IMAGE)
    d = quest.loc.documents[0]
    rec = quest._doc_image()
    blocks = texts(sources_text(app, list(d.source_refs), [rec]))
    sources = app.session.content.sources
    cited = {r.source_id for r in d.source_refs}
    for ref in d.source_refs:
        assert sources[ref.source_id].title in blocks
        assert "Vị trí: %s" % ref.locator in blocks
    for sid, src in sources.items():
        if sid not in cited:
            assert src.title not in blocks
    assert rec["title"] in blocks
    assert any(rec["license"] in b for b in blocks)


# --------------------------------------------------------------------------- quest document card


def test_n_opens_and_closes_document_sources(app):
    quest = open_quest(app, WITH_IMAGE)
    d = quest.loc.documents[0]
    press(app, pygame.K_n)
    top = app.scenes.top
    assert isinstance(top, SourcesScene) and top.overlay
    assert top.title == d.title
    assert quest.state == DOCUMENTS and quest.doc == 0
    press(app, pygame.K_ESCAPE)
    assert app.scenes.top is quest and quest.modal is None  # Esc closes the list, not the location
    press(app, pygame.K_n)
    assert isinstance(app.scenes.top, SourcesScene)
    press(app, pygame.K_n)
    assert app.scenes.top is quest
    press(app, pygame.K_n)
    press(app, pygame.K_RETURN)  # focused "Đóng (Esc)"
    assert app.scenes.top is quest and quest.doc == 0


def test_sources_button_click_opens_list(app):
    quest = open_quest(app, WITHOUT_IMAGE)
    rect = quest.btn_sources.rect
    assert rect.bottom <= DOC_CARD.bottom and rect.x < DOC_CARD.centerx
    pos = rect.center
    run_frames(app, 1, [[pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=1, touch=False),
                         pygame.event.Event(pygame.MOUSEBUTTONUP, pos=pos, button=1, touch=False)]])
    run_frames(app, 1)
    assert isinstance(app.scenes.top, SourcesScene)


@pytest.mark.parametrize("lid", [WITH_IMAGE, WITHOUT_IMAGE])
def test_document_card_has_no_inline_sources(app, monkeypatch, lid):
    quest = open_quest(app, lid)
    d = quest.loc.documents[0]
    spy = DrawSpy(monkeypatch)
    run_frames(app, 1)
    titles = [app.session.content.sources[r.source_id].title for r in d.source_refs]
    assert not [s for s in spy.strings if s.startswith("Nguồn: ")]
    assert not [s for s in spy.strings for t in titles if t in s]
    assert "Nguồn (%d) – phím N" % len(d.source_refs) == quest.btn_sources.label
    assert any("N: nguồn" in s for s in spy.strings)
    body, image = quest._doc_layout()
    assert body.bottom < quest.btn_sources.rect.y
    if image is not None:
        captions = [s for s in spy.strings if s.startswith("Ảnh: ")]
        rec = quest._doc_image()
        assert captions == [caption_line(rec, image.w)]
        assert captions[0].endswith(" · %s" % rec["license"])
        assert image.bottom + 6 + text.line_height(theme.FONT_SMALL) < quest.btn_sources.rect.y


def test_caption_keeps_license_with_long_author():
    rec = {"author": "Tác giả có tên rất dài " * 10, "license": "CC BY-SA 4.0"}
    line = caption_line(rec, 360)
    assert line.startswith("Ảnh: ") and line.endswith(" · CC BY-SA 4.0") and "…" in line
    assert text.text_width(line, theme.FONT_SMALL) <= 360
    short = caption_line({"author": "Ngô Văn A", "license": "Public domain"}, 360)
    assert short == "Ảnh: Ngô Văn A · Public domain"


# --------------------------------------------------------------------------- event cards


def test_event_blocks_show_only_a_source_count(app):
    content = app.session.content
    seen = 0
    for chapter in content.chapters:
        for ev in chapter.events:
            lines = texts(event_blocks(content, ev))
            for ref in ev.sources:
                src = content.sources.get(ref.source_id)
                assert not [s for s in lines if src is not None and src.title in s]
            if ev.sources:
                seen += 1
                assert "Nguồn: %d tư liệu – phím N" % len(ev.sources) in lines
    assert seen


def test_n_in_events_lists_every_revealed_source(app):
    quest = open_quest(app, WITH_IMAGE, EVENTS)
    assert quest.state == EVENTS
    press(app, pygame.K_n)
    top = app.scenes.top
    assert isinstance(top, SourcesScene)
    lines = texts(top.blocks)
    for ref in quest_mod.unique_refs(quest.events):
        assert "Vị trí: %s" % ref.locator in lines
    press(app, pygame.K_ESCAPE)
    assert app.scenes.top is quest and quest.state == EVENTS


def test_review_n_lists_the_event_sources(app, monkeypatch):
    scene = ReviewScene(app, None)
    app.scenes.push(scene)
    run_frames(app, 2)
    ev = next(e for c in app.session.content.chapters for e in c.events if e.sources)
    monkeypatch.setattr(scene, "shown_event", lambda: ev)
    press(app, pygame.K_n)
    top = app.scenes.top
    assert isinstance(top, SourcesScene) and top.title == ev.title


# --------------------------------------------------------------------------- menu and full list


def test_menu_entry_pushes_sources_scene(app):
    menu = app.scenes.top
    assert isinstance(menu, MenuScene)
    btn = next(b for b in menu.focus.buttons if b.label == "Nguồn tham khảo")
    btn.activate()
    run_frames(app, 2)
    top = app.scenes.top
    assert isinstance(top, SourcesScene) and not top.overlay
    press(app, pygame.K_ESCAPE)
    assert app.scenes.top is menu


def test_menu_fits_in_web_guest_mode(app):
    menu = app.scenes.top
    app.is_web = True
    menu._build()
    labels = [b.label for b in menu.focus.buttons]
    assert "Nguồn tham khảo" in labels and "Đăng ký" in labels and len(labels) == 10
    assert max(b.rect.bottom for b in menu.focus.buttons) <= 680


def test_full_sources_scene_renders_and_scrolls(app, monkeypatch):
    scene = SourcesScene(app)
    app.scenes.push(scene)
    run_frames(app, 20)
    assert scene.max_scroll() > 0
    press(app, pygame.K_PAGEDOWN)
    assert scene.scroll > 0
    run_frames(app, 1, [[pygame.event.Event(pygame.MOUSEWHEEL, x=0, y=-3, flipped=False, touch=False)]])
    press(app, pygame.K_DOWN)
    for _ in range(40):
        press(app, pygame.K_PAGEDOWN)
    assert scene.scroll == scene.max_scroll()
    spy = DrawSpy(monkeypatch)
    run_frames(app, 1)
    assert ABOUT_LINE in spy.strings  # last line reachable at the bottom
    press(app, pygame.K_TAB)
    press(app, pygame.K_RETURN)
    assert isinstance(app.scenes.top, MenuScene)
