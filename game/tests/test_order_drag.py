"""Order questions (QuestionPanel): drag threshold, lifted row following the pointer, eased slide of the other
rows, drop, release over a button / focus lost / right click / touch, Lên/Xuống and keys animating like the drag,
and a drag to the answer scoring exactly like submit_order."""
import pygame
import pytest
from core import input as inp
from scenes.quest import QuestionPanel, quest_arrangement
from ui import text, theme

QUEST_RECT = (100, 110, 1080, 590)
REVIEW_RECT = (100, 110, 700, 590)
QID = "q2_van_kiep_thu_tu"
DT = 1 / 60.0


@pytest.fixture(scope="module")
def screen():
    pygame.init()
    return pygame.display.set_mode((1280, 720))


class StubApp:
    def play(self, name):
        pass


def make_panel(content, qid=QID, rect=QUEST_RECT):
    q = content.question_by_id[qid]
    return QuestionPanel(StubApp(), q, "seed", 2, rect, layout=quest_arrangement(q, "run", 0))


def order_ids(content):
    return [qid for qid, q in content.question_by_id.items() if q.type == "order"]


def down(panel, pos, button=1, touch=False):
    return panel.handle(inp.InputEvent(inp.POINTER_DOWN, pos=pos, button=button, touch=touch))


def move(panel, pos, touch=False):
    return panel.handle(inp.InputEvent(inp.POINTER_MOVE, pos=pos, touch=touch))


def up(panel, pos, button=1, touch=False):
    return panel.handle(inp.InputEvent(inp.POINTER_UP, pos=pos, button=button, touch=touch))


def key_down(panel):
    return panel.handle(inp.InputEvent(inp.KEY_DOWN, ("move_down", "down"), key=pygame.K_DOWN))


def tick(panel, n=1):
    for _ in range(n):
        panel.update(DT)


def slot_center(panel, slot):
    return panel._display_rect(panel.rows[slot]).center


def test_click_selects_without_drag(screen, content):
    panel = make_panel(content)
    before = list(panel.rows)
    x, y = slot_center(panel, 1)
    assert down(panel, (x, y))
    move(panel, (x, y + 5))
    up(panel, (x, y + 5))
    assert panel.drag is None and panel.press is None
    assert panel.rows == before and panel.selected == 1


def test_drag_lifts_and_follows_pointer(screen, content):
    panel = make_panel(content)
    before = list(panel.rows)
    n = len(before)
    x, y0 = slot_center(panel, 0)
    down(panel, (x, y0))
    move(panel, (x, y0 + 20))
    assert panel.drag == before[0]
    assert abs(panel.row_y[panel.drag] - (panel.slot_y(0) + 20)) <= 1
    move(panel, (x, y0 + 1000))
    assert panel.row_y[panel.drag] == panel.slot_y(n - 1)
    tick(panel)
    assert panel.lift > 0


def test_neighbours_slide_eased(screen, content):
    panel = make_panel(content)
    before = list(panel.rows)
    x, y0 = slot_center(panel, 0)
    down(panel, (x, y0))
    move(panel, (x, y0 + int(panel.pitch * 0.5 + panel.SWAP_HYSTERESIS + 2)))
    assert panel.rows[:2] == [before[1], before[0]]
    displaced = before[1]
    assert panel.row_y[displaced] == panel.slot_y(1)
    tick(panel)
    assert panel.slot_y(0) < panel.row_y[displaced] < panel.slot_y(1)
    tick(panel, 60)
    for slot, orig in enumerate(panel.rows):
        if orig != panel.drag:
            assert panel.row_y[orig] == panel.slot_y(slot)
    assert panel.animating is False


def test_release_settles_into_slot(screen, content):
    panel = make_panel(content)
    n = len(panel.rows)
    x, y0 = slot_center(panel, 0)
    down(panel, (x, y0))
    for dy in range(6, 90, 6):
        move(panel, (x, y0 + dy))
        tick(panel)
    up(panel, (x, y0 + 90))
    assert panel.drag is None
    tick(panel, 60)
    assert panel.animating is False and panel.lift_orig is None
    assert sorted(panel.rows) == list(range(n))
    for slot, orig in enumerate(panel.rows):
        assert panel.row_y[orig] == panel.slot_y(slot)


def test_release_over_button_ends_drag(screen, content):
    panel = make_panel(content)
    x, y0 = slot_center(panel, 0)
    down(panel, (x, y0))
    move(panel, (x, y0 + 30))
    move(panel, panel.btn_confirm.rect.center)
    up(panel, panel.btn_confirm.rect.center)
    assert panel.drag is None and panel.press is None
    assert panel.attempts == 0
    after = list(panel.rows)
    tick(panel, 60)
    move(panel, slot_center(panel, 0))
    assert panel.rows == after


def test_focus_lost_ends_drag(screen, content):
    panel = make_panel(content)
    x, y0 = slot_center(panel, 0)
    down(panel, (x, y0))
    move(panel, (x, y0 + 30))
    assert panel.drag is not None
    panel.handle(inp.InputEvent(inp.FOCUS_LOST))
    assert panel.drag is None and panel.press is None


def test_right_click_does_not_drag(screen, content):
    panel = make_panel(content)
    before = list(panel.rows)
    x, y0 = slot_center(panel, 0)
    down(panel, (x, y0), button=3)
    move(panel, (x, y0 + 60))
    assert panel.press is None and panel.drag is None
    assert panel.rows == before


def test_touch_drag(screen, content):
    panel = make_panel(content)
    before = list(panel.rows)
    x, y0 = slot_center(panel, 0)
    move(panel, (x, y0), touch=True)
    assert panel.hover is None
    down(panel, (x, y0), touch=True)
    move(panel, (x, y0 + 20), touch=True)
    assert panel.drag == before[0] and panel.hover is None
    assert abs(panel.row_y[panel.drag] - (panel.slot_y(0) + 20)) <= 1
    up(panel, (x, y0 + 20), touch=True)
    assert panel.drag is None and panel.hover is None


def test_hover_with_mouse(screen, content):
    panel = make_panel(content)
    move(panel, slot_center(panel, 1))
    assert panel.hover == panel.rows[1]
    move(panel, (5, 5))
    assert panel.hover is None


def test_keyboard_and_arrow_buttons_animate(screen, content):
    panel = make_panel(content)
    expected = list(panel.rows)
    expected[0], expected[1] = expected[1], expected[0]
    assert key_down(panel)
    assert panel.rows == expected and panel.selected == 1
    tick(panel)
    assert panel.animating is True
    tick(panel, 60)
    assert panel.animating is False
    expected[0], expected[1] = expected[1], expected[0]
    assert down(panel, panel._arrow_rects(0)[1].center)
    assert panel.rows == expected and panel.selected == 1
    tick(panel)
    assert panel.animating is True
    tick(panel, 60)
    assert panel.animating is False


def test_keys_ignored_while_dragging(screen, content):
    panel = make_panel(content)
    x, y0 = slot_center(panel, 0)
    down(panel, (x, y0))
    move(panel, (x, y0 + 20))
    before = list(panel.rows)
    assert key_down(panel)
    assert panel.rows == before and panel.drag is not None


def drag_slot(panel, src, dst):
    """Drag the row at slot `src` until its top is at slot `dst` (6 px per event, one frame each)."""
    x, y = slot_center(panel, src)
    grab = y - panel.slot_y(src)
    target = panel.slot_y(dst) + grab
    down(panel, (x, y))
    step = 6 if target >= y else -6
    while y != target:
        y = min(y + step, target) if step > 0 else max(y + step, target)
        move(panel, (x, y))
        tick(panel)
    up(panel, (x, y))
    tick(panel, 60)


def test_drag_to_answer_then_enter_scores_like_submit_order(screen, content):
    ids = order_ids(content)
    assert ids
    for qid in ids:
        q = content.question_by_id[qid]
        panel = make_panel(content, qid)
        for k in range(len(q.answer)):
            cur = panel.rows.index(q.answer[k])
            if cur != k:
                drag_slot(panel, cur, k)
            assert panel.rows[k] == q.answer[k], qid
        assert panel.rows == list(q.answer)
        assert not panel.animating
        panel.handle(inp.InputEvent(inp.KEY_DOWN, ("interact", "confirm"), key=pygame.K_RETURN))
        assert panel.done and panel.correct
        assert panel.answer_record == {"correct": True, "attempts": 1, "hint_used": False}
        ref = make_panel(content, qid)
        ref.submit_order(list(q.answer))
        assert ref.answer_record == panel.answer_record and ref.row_marks == panel.row_marks


def test_rows_fit_and_draw_in_both_panels(screen, content):
    surface = pygame.Surface((1280, 720))
    for qid in order_ids(content):
        for rect in (QUEST_RECT, REVIEW_RECT):
            panel = make_panel(content, qid, rect)
            for lines in panel._row_lines:
                assert 1 <= len(lines) <= 2
                assert all(text.text_width(line, theme.FONT_SMALL) <= panel.text_w for line in lines)
                assert not lines[-1].endswith(" …"), (qid, lines)
            assert panel.opts_bottom <= panel.btn_hint.rect.y - 60
            panel.draw(surface)                                  # idle
            move(panel, slot_center(panel, 0))
            assert panel.hover is not None
            panel.draw(surface)                                  # hover
            x, y0 = slot_center(panel, 0)
            down(panel, (x, y0))
            move(panel, (x, y0 + 40))
            tick(panel, 3)
            panel.draw(surface)                                  # mid-drag
            shadow, placeholder = panel._shadow, panel._placeholder
            assert shadow is not None and placeholder is not None
            panel.draw(surface)
            assert panel._shadow is shadow and panel._placeholder is placeholder
            up(panel, (x, y0 + 40))
            tick(panel, 60)
            panel.move_row(panel.selected, -1 if panel.selected else 1)
            tick(panel, 2)
            assert panel.animating
            panel.draw(surface)                                  # after move_row, mid-animation
            panel.submit_order(list(panel.q.answer))
            tick(panel, 60)
            panel.draw(surface)                                  # done
            assert panel.done
