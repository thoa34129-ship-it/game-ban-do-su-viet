"""Quest scene (FR-2.5, §B11.5): DIALOGUE -> DOCUMENTS (+ revealed event cards) -> QUESTION(i) -> REWARD | FAILED.

Rule "phải đủ chứng cứ": after the last question the fragment is awarded (REWARD) only if EVERY question of the
location ended correct (1st or 2nd try). Otherwise FAILED ("Chưa đủ chứng cứ"): the wrong questions with their
correct answers, the advice "Hãy đọc lại tư liệu rồi điều tra lại" and the buttons "Đọc lại tư liệu" (restart
from DOCUMENTS, options reshuffled: the seed includes the retry count) and "Về bản đồ". The failed attempt is
saved through SaveManager.attempt_location (location stays available, "!" state on the map); scoring keeps the
first attempt's answers, wrong first tries enter the review queue once per attempt.

- DIALOGUE: procedurally drawn NPC portrait (ui/npc_portrait.py, from npc.appearance; the initials placeholder
  only if drawing fails), typewriter at 60 chars/s (Enter/Space/click skips).
- DOCUMENTS: 1-2 scrollable document cards with a "Nguồn (n) – phím N" button (key N) that opens the full source
  list of the document (scenes/sources.py), then the revealed event cards ("Bạn đã phát hiện sự kiện mới") with
  the tag "Đang kiểm chứng" for unverified events; the event cards only show a source count, N lists them.
- QUESTION: mcq = 4 buttons (keys 1-4), options shuffled with run_id:question_id:retry as seed; order = draggable rows
  (lift, eased slide, placeholder), Lên/Xuống and Tab + up/down; then "Xác nhận". 2 attempts, hint (H) once (-25).
  Icon + text feedback + SFX.
- REWARD: fragment animation; the location is completed through SaveManager.complete_location (merge, write,
  sync trigger), wrong first attempts enter the review queue, location_complete analytics are tracked.
- Esc asks "Thoát? Tiến độ của địa điểm này sẽ không được lưu" and returns to the map without completing. Once a
  question has a try (or a hint) the answers so far are stashed locally after every try; leaving then counts as a
  failed attempt (SaveManager.settle_attempt: first answers kept, retry count + 1, "!" state, review queue), so
  quitting cannot reset a first attempt. A question left open after a wrong try or a hint counts as wrong.
- Images (optional, Wikimedia Commons, core/images.py): a darkened location background, a framed portrait of the
  location's featured historical figure in the dialogue box, a document image with a one-line attribution caption
  ("Ảnh: <author> · <license>", the license always visible; full credit in the sources list), and event card
  thumbnails. Without an image every layout is the drawn version.
"""

import math
import random

import pygame

from core import input as inp
from core.images import event_visual, featured_character
from core.scene import Scene
from logic import review as review_logic
from logic import unlocks
from scenes import draw_background, draw_header
from ui import npc_portrait, text, theme
from ui.widgets import Button, FocusGroup, Modal, draw_icon, draw_panel

DIALOGUE, DOCUMENTS, EVENTS, QUESTION, REWARD = "dialogue", "documents", "events", "question", "reward"
FAILED = "failed"
TYPE_SPEED = 60.0
EXIT_TEXT = "Thoát? Tiến độ của địa điểm này sẽ không được lưu"
# Esc after >= 1 try (or a hint): the answers so far count as this attempt (rule "phải đủ chứng cứ")
EXIT_SAVED_TEXT = "Thoát? Các câu đã trả lời vẫn được tính, địa điểm chưa nhận mảnh ghép (dấu ! trên bản đồ)"
EXIT_PASSED_TEXT = "Thoát? Bạn đã trả lời đúng tất cả câu hỏi, mảnh ghép vẫn được nhận"
FAIL_TITLE = "Chưa đủ chứng cứ"
FAIL_ADVICE = "Hãy đọc lại tư liệu rồi điều tra lại."
FAIL_MAP_TOAST = "Chưa đủ chứng cứ: %s – địa điểm có dấu ! trên bản đồ"
FAIL_CARD = pygame.Rect(140, 104, 1000, 530)
UNVERIFIED_TAG = "Đang kiểm chứng"
STEP_LABELS = ((DIALOGUE, "Hội thoại"), (DOCUMENTS, "Tư liệu"), (QUESTION, "Câu hỏi"), (REWARD, "Phần thưởng"))
STEP_SEP = " · "
STEP_POS = (42, 74)                 # same place as draw_header's subtitle
STEP_PAD_X = 8                      # current step: horizontal padding inside its pill
STEP_PILL_BORDER = tuple((a + p) // 2 for a, p in zip(theme.ACCENT, theme.PANEL))  # accent, half strength

NPC_PANEL = pygame.Rect(100, 130, 240, 300)   # fictional NPC: drawn portrait (ui/npc_portrait.py)
NPC_ART = NPC_PANEL.inflate(-12, -12)

# Images (core/images.py). Every image is optional: without one the layout is exactly the drawn version.
PORTRAIT_SIZE = (150, 188)          # featured historical figure in the dialogue box
PORTRAIT_SIDE = PORTRAIT_SIZE[0] + 20
DOC_IMAGE_SIZE = (360, 300)         # document image (contain) beside the document body
CARD_THUMB_SIZES = {"thumb": (160, 120), "portrait": (96, 120)}
CARD_THUMB_TOP = 44                 # below the "Đang kiểm chứng" tag
TAG_ROOM = 190                      # title width kept free for the tag
DOC_CARD = pygame.Rect(100, 110, 1080, 510)
EVENTS_AREA = pygame.Rect(100, 156, 1080, 464)  # card list below the "Bạn đã phát hiện sự kiện mới" heading
DOC_SOURCES_BTN = pygame.Rect(DOC_CARD.x + 24, DOC_CARD.bottom - 56, 300, 44)   # bottom-left corner of the card
EVENTS_SOURCES_BTN = pygame.Rect(EVENTS_AREA.right - 300, 104, 300, 44)         # right of the events heading
DOC_BODY_TOP = DOC_CARD.y + 90
DOC_BODY_H = DOC_SOURCES_BTN.y - 12 - DOC_BODY_TOP
SOURCES_HINT = "N: nguồn"


def initials(name):
    words = [w for w in name.split() if w]
    if not words:
        return "?"
    if len(words) == 1:
        return words[0][:2].upper()
    return (words[0][0] + words[-1][0]).upper()


def ellipsize(line, size, width):
    """`line` cut with " …" so it fits in `width` px."""
    if text.text_width(line, size) <= width:
        return line
    while line and text.text_width(line + " …", size) > width:
        line = line[:-1].rstrip()
    return line + " …"


def step_style(status):
    """(color, weight) of a header step label: "current" gold + bold (on a PANEL pill), "done" normal text,
    "todo" muted. Every colour is a theme.TEXT_PAIRS pair (>= 4.5:1)."""
    if status == "current":
        return theme.ACCENT, "bold"
    if status == "done":
        return theme.TEXT, "regular"
    return theme.TEXT_MUTED, "regular"


def draw_steps(surf, steps, pos=STEP_POS, size=theme.FONT_BODY):
    """Step indicator "Hội thoại · Tư liệu · Câu hỏi · Phần thưởng": `steps` = [(label, status)], the current
    step marked by colour, weight and a pill (no brackets); every label shares the regular font's baseline.
    Text surfaces come from ui.text's render cache. Returns one rect per step (the pill for the current one)."""
    x, y = pos
    ascent = text.font(size).get_ascent()
    sep_w = text.text_width(STEP_SEP, size)
    rects = []
    for i, (label, status) in enumerate(steps):
        if i:
            text.draw(surf, STEP_SEP, (x, y), size, theme.TEXT_MUTED)
            x += sep_w
        color, weight = step_style(status)
        img = text.render(label, size, color, weight)
        top = y + ascent - text.font(size, weight).get_ascent()
        if status == "current":
            pill = pygame.Rect(x, y, img.get_width() + 2 * STEP_PAD_X, text.font(size).get_height())
            pygame.draw.rect(surf, theme.PANEL, pill, border_radius=pill.h // 2)
            pygame.draw.rect(surf, STEP_PILL_BORDER, pill, 1, border_radius=pill.h // 2)
            surf.blit(img, (x + STEP_PAD_X, top))
            rects.append(pill)
            x = pill.right
        else:
            surf.blit(img, (x, top))
            rects.append(pygame.Rect(x, top, img.get_width(), img.get_height()))
            x += img.get_width()
    return rects


def source_line(content, ref):
    src = content.sources.get(ref.source_id)
    title = src.title if src is not None else ref.source_id
    return "%s, %s" % (title, ref.locator)


def event_blocks(content, ev):
    """(text, size, color, weight) blocks of an event card."""
    blocks = [(ev.title, theme.FONT_BODY, theme.TEXT, "bold"), (ev.date_label, theme.FONT_SMALL, theme.ACCENT, "bold"),
              (ev.summary, theme.FONT_SMALL, theme.TEXT, "regular")]
    names = [content.characters[c].name for c in ev.character_ids if c in content.characters]
    if names:
        blocks.append(("Nhân vật: " + ", ".join(names), theme.FONT_SMALL, theme.TEXT_MUTED, "regular"))
    if ev.sources:
        # Sources are listed in full by the sources overlay (key N), not on the card.
        blocks.append(("Nguồn: %d tư liệu – phím N" % len(ev.sources), theme.FONT_SMALL, theme.TEXT_MUTED,
                       "regular"))
    return blocks


def caption_line(rec, width, size=theme.FONT_SMALL):
    """One-line image caption "Ảnh: <author> · <license>" fitting `width` px: only the author is shortened, so
    the license always stays visible."""
    head, tail = "Ảnh: ", " · %s" % rec.get("license")
    room = width - text.text_width(head, size) - text.text_width(tail, size)
    author = str(rec.get("author") or "")
    return head + ellipsize(author, size, max(0, room)) + tail


def sources_label(n):
    return "Nguồn (%d) – phím N" % n


def unique_refs(events):
    """Source refs of `events` in order, without duplicates."""
    out, seen = [], set()
    for ev in events:
        for ref in ev.sources:
            if ref not in seen:
                seen.add(ref)
                out.append(ref)
    return out


def card_visual(ev, images):
    """(surface, w, h) of the event card thumbnail (own thumbnail, else a character portrait), or None."""
    if images is None:
        return None
    vis = event_visual(ev, images)
    if vis is None:
        return None
    rec, kind = vis
    w, h = CARD_THUMB_SIZES[kind]
    img = images.surface(rec, (w, h), "cover")
    return (img, w, h) if img is not None else None


def _block_widths(blocks, width, visual):
    """Wrap width of each block: the title leaves room for the tag, the rest for the thumbnail."""
    side = visual[1] + 16 if visual else 0
    return [width - (max(TAG_ROOM, side) if i == 0 else side) for i in range(len(blocks))]


def event_card_height(content, ev, width, visual=None):
    """Height of an event card `width` px wide (the same numbers draw_event_card uses)."""
    blocks = event_blocks(content, ev)
    widths = _block_widths(blocks, width - 40, visual)
    height = 20 + sum(text.wrapped_height(t, s, bw, w) + 6 for (t, s, _c, w), bw in zip(blocks, widths)) + 20
    if visual:
        height = max(height, CARD_THUMB_TOP + visual[2] + 16)
    return height


def draw_event_card(surf, content, ev, rect, scroll=0, images=None):
    """Draw one event card inside `rect` (clipped); returns the card height. With `images` (ImageLibrary) the
    card shows a small thumbnail on the right when the event or one of its characters has an image."""
    rect = pygame.Rect(rect)
    width = rect.w - 40
    visual = card_visual(ev, images)
    blocks = event_blocks(content, ev)
    widths = _block_widths(blocks, width, visual)
    height = event_card_height(content, ev, rect.w, visual)
    card = pygame.Rect(rect.x, rect.y - int(scroll), rect.w, height)
    old = surf.get_clip()
    surf.set_clip(rect.clip(old))
    pygame.draw.rect(surf, theme.PANEL_LIGHT, card, border_radius=theme.RADIUS)
    pygame.draw.rect(surf, theme.BORDER, card, 1, border_radius=theme.RADIUS)
    pygame.draw.rect(surf, theme.ACCENT, pygame.Rect(card.x, card.y + 8, 4, card.h - 16), border_radius=2)
    y = card.y + 16
    for (t, size, color, weight), bw in zip(blocks, widths):
        h = text.draw_wrapped(surf, t, pygame.Rect(card.x + 20, y, bw, 2000), size, color, weight)
        y += h + 6
    if visual:
        img, w, h = visual
        frame = pygame.Rect(card.right - 16 - w, card.y + CARD_THUMB_TOP, w, h)
        pygame.draw.rect(surf, theme.SHADOW, frame.move(0, 3), border_radius=4)
        surf.blit(img, frame)
        pygame.draw.rect(surf, theme.BORDER, frame, 1, border_radius=4)
    if not ev.verified:
        tag = text.render(UNVERIFIED_TAG, theme.FONT_SMALL, theme.TEXT_DARK, "bold")
        tr = tag.get_rect(topright=(card.right - 16, card.y + 14)).inflate(16, 6)
        pygame.draw.rect(surf, theme.ACCENT, tr, border_radius=tr.h // 2)
        surf.blit(tag, tag.get_rect(center=tr.center))
    surf.set_clip(old)
    return height


def quest_seed(run_id, question_id, retry=0):
    """Shuffle seed of a quest question. It includes the retry count (failed attempts of the location in this
    run), so a retry after "Chưa đủ chứng cứ" shows the options / rows in new positions."""
    return "%s:%s:%d" % (run_id, question_id, int(retry))


def _shuffled(question, seed):
    rng = random.Random(str(seed))
    out = list(range(len(question.options)))
    rng.shuffle(out)
    if question.type != "mcq" and out == list(question.answer):
        out = out[1:] + out[:1]  # an order question never starts solved
    return out


def arrangement(question, seed, previous=None):
    """On-screen arrangement for `seed`: mcq -> display (screen index -> option index), order -> starting rows.
    With `previous` (the arrangement shown in the previous attempt) the positions cannot be memorised: the
    correct mcq option always moves to another button and an order question never repeats its start rows."""
    out = _shuffled(question, seed)
    if previous is None or len(out) < 2:
        return out
    if question.type == "mcq":
        if out.index(question.answer) == list(previous).index(question.answer):
            out = out[1:] + out[:1]
    elif out == list(previous):
        out = out[1:] + out[:1]
        if out == list(question.answer):
            out = out[1:] + out[:1]
    return out


def quest_arrangement(question, run_id, retry=0):
    """Arrangement of a quest question at attempt `retry` (0 = first), each attempt compared with the one before."""
    out = arrangement(question, quest_seed(run_id, question.id, 0))
    for r in range(1, int(retry) + 1):
        out = arrangement(question, quest_seed(run_id, question.id, r), out)
    return out


def correct_answer_text(question):
    """Short text of the correct answer (fail screen): the option, or the options in the correct order."""
    if question.type == "mcq":
        return question.options[question.answer]
    # numbered, comma separated: the UI font (Be Vietnam Pro) has no arrow glyph
    return ", ".join("%d. %s" % (n + 1, question.options[i]) for n, i in enumerate(question.answer))


def clamp_lines(line, size, width, max_lines, weight="regular"):
    """Wrapped lines of `line`, at most `max_lines`, the last one ending with " …" when cut."""
    lines = list(text.wrap(line, size, width, weight))
    if len(lines) <= max_lines:
        return lines
    lines = lines[:max_lines]
    last = lines[-1]
    while last and text.text_width(last + " …", size, weight) > width:
        last = last[:-1]
    lines[-1] = last.rstrip() + " …"
    return lines


class QuestionPanel:
    """One question, shared by the quest (2 attempts, scored) and the review (1 attempt).

    Order questions: `rows` (slot -> option index) is the only state scoring reads. `row_y` (option index ->
    animated top y) eases toward each row's slot in update(dt), so every change of `rows` (drag, Lên/Xuống, keys,
    the revealed answer) slides. A press becomes a drag after DRAG_THRESHOLD px; the lifted row follows the
    pointer with its grab offset and the others open a placeholder slot."""

    ROW_H = 50
    ROW_H_2LINES = 56
    ROW_GAP = 8
    DRAG_THRESHOLD = 8      # px, as in scenes/timeline.py
    EASE_RATE = 18.0        # 1/s, slide of the rows
    LIFT_RATE = 22.0        # 1/s, lift of the dragged row
    SNAP_PX = 0.5
    SWAP_HYSTERESIS = 4     # px past the half-way point before the lifted row takes a neighbour's slot
    DT_MAX = 0.05

    def __init__(self, app, question, seed, max_attempts=2, rect=(100, 100, 1080, 580), on_next=None,
                 on_hint=None, on_answer=None, layout=None):
        self.app = app
        self.q = question
        self.rect = pygame.Rect(rect)
        self.max_attempts = max_attempts
        self.on_next = on_next
        self.on_hint = on_hint
        self.on_answer = on_answer
        self.attempts = 0
        self.hint_used = False
        self.done = False
        self.correct = False
        self.first_correct = None
        self.feedback = None          # ("ok" | "bad", text)
        self.row_marks = None
        n = len(question.options)
        layout = list(layout) if layout is not None else arrangement(question, seed)
        self.prompt_h = text.wrapped_height(question.prompt, theme.FONT_HEADING - 2, self.rect.w - 40, "bold")
        self.opts_y = self.rect.y + 16 + self.prompt_h + 14
        if question.type == "mcq":
            self.display = layout
            bw = (self.rect.w - 60) // 2
            self.option_buttons = []
            for i, orig in enumerate(self.display):
                x = self.rect.x + 20 + (i % 2) * (bw + 20)
                y = self.opts_y + (i // 2) * 96
                self.option_buttons.append(Button((x, y, bw, 84), "%d. %s" % (i + 1, question.options[orig]),
                                                  self._chooser(i), size=theme.FONT_BODY - 2))
            self.opts_bottom = self.opts_y + 2 * 96
        else:
            self.rows = layout
            self.selected = 0
            self.press = None         # (option index, (x0, y0), grab_dy) until the drag threshold is passed
            self.drag = None          # option index of the lifted row
            self.grab_dy = 0.0
            self.drag_y = 0.0
            self.lift = 0.0
            self.lift_orig = None     # row drawn lifted (kept after the drop until lift reaches 0)
            self.hover = None         # option index under the mouse (never set by touch)
            self.text_w = self.rect.w - 190 - 110
            self._row_lines = [clamp_lines(o, theme.FONT_SMALL, self.text_w, 2) for o in question.options]
            two = any(len(lines) > 1 for lines in self._row_lines)
            self.row_h = self.ROW_H_2LINES if two else self.ROW_H
            self.pitch = self.row_h + self.ROW_GAP
            self.row_y = [0.0] * n
            for slot, orig in enumerate(self.rows):
                self.row_y[orig] = float(self.slot_y(slot))
            self._shadow = None
            self._placeholder = None
            self.opts_bottom = self.opts_y + n * self.pitch
        by = self.rect.bottom - 60
        self.btn_hint = Button((self.rect.x + 20, by, 200, 50), "Gợi ý (H)", self.use_hint)
        self.btn_confirm = Button((self.rect.right - 430, by, 200, 50), "Xác nhận (Enter)", self.submit_order,
                                  primary=True)
        self.btn_next = Button((self.rect.right - 220, by, 200, 50), "Tiếp (Enter)", self._next, primary=True)
        self._sync_buttons()
        if question.type == "mcq":
            self.focus = FocusGroup(self.option_buttons + [self.btn_hint],
                                    next_keys=("tab", "right", "down"), prev_keys=("tab_prev", "left", "up"))

    # ------------------------------------------------------------------ state

    def _sync_buttons(self):
        self.btn_hint.enabled = not self.hint_used and not self.done
        self.btn_next.enabled = self.done
        self.btn_confirm.enabled = not self.done and self.q.type == "order"

    @property
    def answer_record(self):
        return {"correct": bool(self.correct), "attempts": max(1, self.attempts), "hint_used": bool(self.hint_used)}

    @property
    def first_wrong(self):
        return self.first_correct is False

    def correct_display_index(self):
        """mcq: on-screen index (0-3) of the correct option."""
        return self.display.index(self.q.answer)

    def _resolve(self, correct):
        self.attempts += 1
        if self.first_correct is None:
            self.first_correct = bool(correct)
        if correct:
            self.done, self.correct = True, True
            self.feedback = ("ok", "Chính xác!")
            self.app.play("correct")
        elif self.attempts >= self.max_attempts:
            self.done, self.correct = True, False
            self.app.play("wrong")
            if self.q.type == "order":
                # Show the correct order without ✓ marks: the player's answer was wrong.
                self.feedback = ("bad", "Sai rồi – thứ tự đúng được hiển thị bên dưới")
                self.rows = list(self.q.answer)
                self.row_marks = None
            else:
                self.feedback = ("bad", "Sai rồi – đáp án đúng được tô sáng (i)")
        else:
            left = self.max_attempts - self.attempts
            self.feedback = ("bad", "Chưa đúng – hãy thử lại (còn %d lần)" % left)
            self.app.play("wrong")
        self._sync_buttons()
        if self.on_answer is not None:
            self.on_answer(self, correct)

    def _chooser(self, i):
        return lambda: self.choose(i)

    def choose(self, display_index):
        if self.done or self.q.type != "mcq" or not 0 <= display_index < len(self.display):
            return
        btn = self.option_buttons[display_index]
        if not btn.enabled:
            return
        correct = self.display[display_index] == self.q.answer
        if not correct:
            btn.enabled = False
            btn.icon = "cross"
        else:
            btn.selected = True
            btn.icon = "check"
        self._resolve(correct)
        if self.done:
            ok = self.option_buttons[self.correct_display_index()]
            # ✓ only when the player picked it; a revealed answer after failing gets the (i) icon.
            ok.selected, ok.icon, ok.enabled = True, ("check" if self.correct else "info"), True
            for b in self.option_buttons:
                b.action = None

    def submit_order(self, rows=None):
        if self.done or self.q.type != "order":
            return
        self._end_press()
        if rows is not None:
            self.rows = list(rows)
        answer = list(self.q.answer)
        self.row_marks = [self.rows[i] == answer[i] for i in range(len(answer))]
        self._resolve(self.rows == answer)

    def use_hint(self):
        if self.hint_used or self.done:
            return
        self.hint_used = True
        self._sync_buttons()
        self.app.play("click")
        if self.on_hint is not None:
            self.on_hint(self)

    def _next(self):
        if self.done and self.on_next is not None:
            self.on_next()

    def move_row(self, i, step):
        j = i + step
        if self.done or not (0 <= i < len(self.rows) and 0 <= j < len(self.rows)):
            return
        self.rows[i], self.rows[j] = self.rows[j], self.rows[i]
        self.selected = j
        self.row_marks = None

    def slot_y(self, i):
        return self.opts_y + i * self.pitch

    def _row_rect(self, i):
        """Static rect of slot `i`."""
        return pygame.Rect(self.rect.x + 20, self.slot_y(i), self.rect.w - 190, self.row_h)

    def _display_rect(self, orig):
        """Rect where option `orig` is drawn now (animated)."""
        return pygame.Rect(self.rect.x + 20, int(round(self.row_y[orig])), self.rect.w - 190, self.row_h)

    def _arrow_rects(self, i):
        r = self._row_rect(i)
        return pygame.Rect(r.right + 10, r.y, 64, r.h), pygame.Rect(r.right + 80, r.y, 64, r.h)

    def _row_at(self, pos):
        """Option index of the row drawn under `pos` (topmost first), or None."""
        order = [self.lift_orig] if self.lift_orig is not None else []
        if 0 <= self.selected < len(self.rows):
            order.append(self.rows[self.selected])
        order += reversed(self.rows)
        for orig in order:
            if self._display_rect(orig).collidepoint(pos):
                return orig
        return None

    def _end_press(self):
        self.press = None
        self.drag = None

    @property
    def animating(self):
        """True while a row slides toward its slot or the lift has not settled."""
        if self.q.type != "order":
            return False
        for slot, orig in enumerate(self.rows):
            if orig != self.drag and abs(self.row_y[orig] - self.slot_y(slot)) >= self.SNAP_PX:
                return True
        return self.lift != (1.0 if self.drag is not None else 0.0)

    def update(self, dt):
        if self.q.type != "order":
            return
        dt = max(0.0, min(self.DT_MAX, float(dt)))
        if self.done and (self.press is not None or self.drag is not None):
            self._end_press()
        k = 1.0 - math.exp(-self.EASE_RATE * dt)
        for slot, orig in enumerate(self.rows):
            if orig == self.drag:
                continue  # the lifted row stays under the pointer
            target = self.slot_y(slot)
            y = self.row_y[orig]
            y += (target - y) * k
            if abs(target - y) < self.SNAP_PX:
                y = float(target)
            self.row_y[orig] = y
        goal = 1.0 if self.drag is not None else 0.0
        if self.lift != goal:
            self.lift += (goal - self.lift) * (1.0 - math.exp(-self.LIFT_RATE * dt))
            if abs(goal - self.lift) < 0.01:
                self.lift = goal
        if self.lift == 0.0 and self.drag is None:
            self.lift_orig = None

    def _drag_move(self, pos):
        if self.drag is None:
            orig, (x0, y0), grab = self.press
            if math.hypot(pos[0] - x0, pos[1] - y0) <= self.DRAG_THRESHOLD:
                return
            self.press = None
            self.drag = self.lift_orig = orig
            self.grab_dy = grab
            self.hover = None
        n = len(self.rows)
        self.drag_y = max(float(self.slot_y(0)), min(float(self.slot_y(n - 1)), float(pos[1]) - self.grab_dy))
        self.row_y[self.drag] = self.drag_y
        cur = self.rows.index(self.drag)
        new = max(0, min(n - 1, int(math.floor((self.drag_y - self.opts_y) / self.pitch + 0.5))))
        if new != cur and abs(self.drag_y - self.slot_y(cur)) > self.pitch / 2.0 + self.SWAP_HYSTERESIS:
            self.rows.pop(cur)
            self.rows.insert(new, self.drag)
            self.selected = new
            self.row_marks = None

    # ------------------------------------------------------------------ events

    def handle(self, ev):
        if self.q.type == "order" and (self.press is not None or self.drag is not None):
            # An active press/drag owns the pointer, so a release over a button always ends it.
            if ev.kind in (inp.POINTER_UP, inp.FOCUS_LOST):
                self._end_press()
                return True
            if ev.kind == inp.POINTER_MOVE:
                self._drag_move(ev.pos)
                return True
            if ev.kind == inp.POINTER_DOWN:
                return True
        for b in (self.btn_hint, self.btn_next) + ((self.btn_confirm,) if self.q.type == "order" else ()):
            if b.handle(ev):
                return True
        if ev.kind == inp.KEY_DOWN:
            if ev.is_("hint"):
                self.use_hint()
                return True
            if ev.is_("confirm") and self.done:
                self._next()
                return True
            if self.q.type == "mcq":
                if ev.digit is not None and 1 <= ev.digit <= len(self.display):
                    self.choose(ev.digit - 1)
                    return True
                return self.focus.handle(ev)
            n = len(self.rows)
            if ev.is_("confirm"):
                self.submit_order()
            elif self.drag is not None and (ev.is_("up") or ev.is_("down")):
                pass  # the pointer owns the order while a row is lifted
            elif ev.is_("up"):
                self.move_row(self.selected, -1)
            elif ev.is_("down"):
                self.move_row(self.selected, 1)
            elif ev.is_("tab"):
                self.selected = (self.selected + 1) % n
            elif ev.is_("tab_prev"):
                self.selected = (self.selected - 1) % n
            elif ev.digit is not None and 1 <= ev.digit <= n:
                self.selected = ev.digit - 1
            else:
                return False
            return True
        if self.q.type == "mcq":
            return self.focus.handle(ev)
        if self.done or not ev.is_pointer:
            if self.done:
                self.hover = None
            return False
        if ev.kind == inp.POINTER_DOWN:
            for i in range(len(self.rows)):
                up, down = self._arrow_rects(i)
                if up.collidepoint(ev.pos):
                    self.move_row(i, -1)
                    return True
                if down.collidepoint(ev.pos):
                    self.move_row(i, 1)
                    return True
            if ev.button != 1:
                return False  # right click never drags
            orig = self._row_at(ev.pos)
            if orig is not None:
                self.press = (orig, (ev.pos[0], ev.pos[1]), ev.pos[1] - self.row_y[orig])
                self.selected = self.rows.index(orig)
                self.hover = None
                return True
        elif ev.kind == inp.POINTER_MOVE:
            self.hover = None if ev.touch else self._row_at(ev.pos)
        return False

    # ------------------------------------------------------------------ draw

    def _shadow_surface(self):
        if self._shadow is None:
            w, h = self.rect.w - 190 + 16, self.row_h + 16
            self._shadow = pygame.Surface((w, h), pygame.SRCALPHA)
            for inset, alpha in ((0, 60), (3, 100), (6, 150)):
                pygame.draw.rect(self._shadow, (*theme.SHADOW, alpha), pygame.Rect(inset, inset, w - 2 * inset,
                                                                                 h - 2 * inset), border_radius=10)
        return self._shadow

    def _placeholder_surface(self):
        """Landing slot of the lifted row: dark fill with a dashed yellow outline."""
        if self._placeholder is None:
            w, h = self.rect.w - 190, self.row_h
            ph = pygame.Surface((w, h), pygame.SRCALPHA)
            pygame.draw.rect(ph, (*theme.BG_DEEP, 200), ph.get_rect(), border_radius=8)
            color = (*theme.FOCUS, 170)
            dash, gap, r = 10, 6, 8
            for x in range(r, w - r, dash + gap):
                x2 = min(x + dash, w - r)
                pygame.draw.line(ph, color, (x, 1), (x2, 1), 2)
                pygame.draw.line(ph, color, (x, h - 2), (x2, h - 2), 2)
            for y in range(r, h - r, dash + gap):
                y2 = min(y + dash, h - r)
                pygame.draw.line(ph, color, (1, y), (1, y2), 2)
                pygame.draw.line(ph, color, (w - 2, y), (w - 2, y2), 2)
            self._placeholder = ph
        return self._placeholder

    def _draw_row(self, surf, orig, slot, r, style):
        """One order row; style: "idle" | "hover" | "selected" | "lifted"."""
        active = style in ("selected", "lifted")
        hot = active or style == "hover"
        pygame.draw.rect(surf, theme.BUTTON_HOVER if hot else theme.BUTTON, r, border_radius=8)
        if active:
            pygame.draw.rect(surf, theme.FOCUS, r, 3, border_radius=8)
        else:
            pygame.draw.rect(surf, theme.BORDER, r, 2 if hot else 1, border_radius=8)
        if not self.done:
            draw_icon(surf, "grip", (r.x + 22, r.centery), 16, theme.TEXT if hot else theme.TEXT_MUTED)
        text.draw(surf, str(slot + 1), (r.x + 50, r.centery), theme.FONT_BODY, theme.ACCENT, "bold", anchor="center")
        lines = self._row_lines[orig]
        lh = text.line_height(theme.FONT_SMALL)
        y = r.centery - len(lines) * lh // 2
        for line in lines:
            text.draw(surf, line, (r.x + 70, y), theme.FONT_SMALL, theme.TEXT)
            y += lh
        if self.row_marks is not None:
            ok = self.row_marks[slot]
            draw_icon(surf, "check" if ok else "cross", (r.right - 24, r.centery), 22,
                      theme.SUCCESS_TEXT if ok else theme.DANGER_TEXT)

    def _draw_rows(self, surf):
        """Order list: Lên/Xuống, placeholder, resting rows, the selected row, the lifted row on top."""
        if not self.done:
            for i in range(len(self.rows)):
                for rr, label in zip(self._arrow_rects(i), ("Lên", "Xuống")):
                    pygame.draw.rect(surf, theme.BUTTON, rr, border_radius=6)
                    pygame.draw.rect(surf, theme.BORDER, rr, 1, border_radius=6)
                    text.draw(surf, label, rr.center, theme.FONT_SMALL, theme.TEXT, anchor="center")
        lifted = self.drag if self.drag is not None else (self.lift_orig if self.lift > 0 else None)
        if self.drag is not None:
            surf.blit(self._placeholder_surface(), self._row_rect(self.rows.index(self.drag)))
        sel = self.rows[self.selected] if not self.done and 0 <= self.selected < len(self.rows) else None
        for slot, orig in enumerate(self.rows):
            if orig != lifted and orig != sel:
                self._draw_row(surf, orig, slot, self._display_rect(orig), "hover" if orig == self.hover else "idle")
        if sel is not None and sel != lifted:
            r = self._display_rect(sel)
            if abs(self.row_y[sel] - self.slot_y(self.selected)) >= self.SNAP_PX:
                shadow = self._shadow_surface()  # sliding (Lên/Xuống, keys): drawn above the row it passes
                shadow.set_alpha(90)
                surf.blit(shadow, (r.x - 8, r.y + 2))
            self._draw_row(surf, sel, self.selected, r, "selected")
        if lifted is not None:
            lift = self.lift
            r = self._display_rect(lifted)
            shadow = self._shadow_surface()
            shadow.set_alpha(int(220 * lift))
            surf.blit(shadow, (r.x - 8, r.y - 2 + int(8 * lift)))
            self._draw_row(surf, lifted, self.rows.index(lifted), r.inflate(int(8 * lift), int(4 * lift)), "lifted")

    def draw(self, surf):
        draw_panel(surf, self.rect)
        text.draw_wrapped(surf, self.q.prompt, pygame.Rect(self.rect.x + 20, self.rect.y + 16, self.rect.w - 40,
                                                            self.prompt_h + 4), theme.FONT_HEADING - 2, theme.TEXT, "bold")
        if self.q.type == "mcq":
            self.focus.draw(surf, show_focus=not self.done)
        else:
            self._draw_rows(surf)
            if not self.done:
                text.draw(surf, "Kéo thả, hoặc Tab chọn dòng và mũi tên lên/xuống để đổi chỗ",
                          (self.rect.x + 20, self.opts_bottom + 2), theme.FONT_SMALL, theme.TEXT_MUTED)
        y = self.opts_bottom + 30
        area_w = self.rect.w - 40
        if self.feedback is not None:
            kind, msg = self.feedback
            color = theme.SUCCESS_TEXT if kind == "ok" else theme.DANGER_TEXT
            draw_icon(surf, "check" if kind == "ok" else "cross", (self.rect.x + 32, y + 14), 24, color)
            text.draw(surf, msg, (self.rect.x + 54, y), theme.FONT_BODY, color, "bold")
            y += 34
        if self.hint_used:
            room = max(0, min(90, self.btn_hint.rect.y - 6 - y))
            h = text.draw_wrapped(surf, "Gợi ý: " + self.q.hint, pygame.Rect(self.rect.x + 20, y, area_w, room),
                                  theme.FONT_SMALL, theme.ACCENT)
            y += min(h, 90) + 6
        if self.done:
            text.draw_wrapped(surf, self.q.explanation, pygame.Rect(self.rect.x + 20, y, area_w,
                                                                     max(0, self.rect.bottom - 70 - y)),
                              theme.FONT_SMALL, theme.TEXT)
        self.btn_hint.draw(surf)
        if self.q.type == "order" and not self.done:
            self.btn_confirm.draw(surf)
        self.btn_next.draw(surf)


class QuestScene(Scene):
    active_time = True

    def __init__(self, app, chapter_id, location_id):
        super().__init__(app)
        self.cid = chapter_id
        session = app.session
        self.content = session.content
        self.chapter = self.content.chapter(chapter_id)
        self.loc = self.chapter.location_by_id[location_id]
        run = session.save.run(chapter_id)
        self.run_id = run["run_id"] if run else "norun"
        self.events = [self.chapter.event_by_id[e] for e in self.loc.reveals_event_ids if e in self.chapter.event_by_id]
        self.questions = [self.chapter.question_by_id[q] for q in self.loc.question_ids if q in self.chapter.question_by_id]
        self.state = DIALOGUE
        self.line = 0
        self.typed = 0.0
        self.doc = 0
        self.scroll = 0.0
        self.qi = 0
        self.panel = None
        self.answers = {}
        self.wrong_first = []
        self.modal = None
        self.reward_t = 0.0
        self.completed = False
        # Rule "phải đủ chứng cứ": retry = failed attempts of this location in the run (part of the shuffle seed).
        # An attempt left open earlier (e.g. the scene was closed without "Thoát") is settled first.
        session.save.settle_attempt(chapter_id)
        self.retry = session.save.location_attempts(chapter_id, location_id)
        self.attempt_saved = False
        self.failed = []              # questions that ended wrong in the attempt just played (FAILED screen)
        self._drag_y = None
        self.btn_next = Button((960, 640, 260, 54), "Tiếp (Enter)", self.advance, primary=True)
        bw = 360
        self.btn_reread = Button((FAIL_CARD.centerx - bw - 10, FAIL_CARD.bottom - 74, bw, 54), "Đọc lại tư liệu (Enter)",
                                 self.restart, primary=True)
        self.btn_map = Button((FAIL_CARD.centerx + 10, FAIL_CARD.bottom - 74, bw, 54), "Về bản đồ (Esc)", self.finish)
        self.fail_focus = FocusGroup([self.btn_reread, self.btn_map], next_keys=("tab", "right", "down"),
                                     prev_keys=("tab_prev", "left", "up"))
        self.btn_prev = Button((60, 640, 200, 54), "Trước", self.back_doc)
        self.btn_sources = Button(DOC_SOURCES_BTN, sources_label(0), self.open_sources, icon="info")
        if not self.loc.dialogue:
            self._goto(DOCUMENTS)

    def counts_active_time(self):
        """Only answering questions is timed: reading the dialogue, documents and event cards (and the reward /
        "Chưa đủ chứng cứ" screens) never costs speed points."""
        return self.modal is None and self.state == QUESTION

    def on_enter(self):
        if self.app.session.save.run(self.cid) is None:
            self.app.scenes.pop()

    # ------------------------------------------------------------------ flow

    def _line_text(self):
        return self.loc.dialogue[self.line].text if self.line < len(self.loc.dialogue) else ""

    def _goto(self, state):
        self.state = state
        self.scroll = 0.0
        if state == DOCUMENTS and not self.loc.documents:
            return self._goto(EVENTS)
        if state == EVENTS and not self.events:
            return self._goto(QUESTION)
        if state == QUESTION:
            if self.qi >= len(self.questions):
                # The fragment needs every question of the location answered correctly (1st or 2nd try).
                passed = unlocks.location_passed(self.answers, [q.id for q in self.questions])
                return self._goto(REWARD if passed else FAILED)
            self._new_panel()
        if state == REWARD:
            self._complete()
        if state == FAILED:
            self._fail()
        self.btn_next.label = {DIALOGUE: "Tiếp (Enter)", DOCUMENTS: "Tiếp (Enter)", EVENTS: "Trả lời câu hỏi (Enter)",
                               QUESTION: "Tiếp (Enter)", REWARD: "Về bản đồ (Enter)",
                               FAILED: "Đọc lại tư liệu (Enter)"}[state]

    def _new_panel(self):
        q = self.questions[self.qi]
        self.panel = QuestionPanel(self.app, q, quest_seed(self.run_id, q.id, self.retry), 2, (100, 110, 1080, 590),
                                   on_next=self.advance, on_hint=self._on_hint, on_answer=self._on_answer,
                                   layout=quest_arrangement(q, self.run_id, self.retry))

    def _on_hint(self, panel):
        self.app.track("hint_used", self.cid, {"question_id": panel.q.id})
        self._stash()

    def _on_answer(self, panel, correct):
        if panel.done:
            rec = panel.answer_record
            self.answers[panel.q.id] = rec
            if panel.first_wrong:
                self.wrong_first.append(panel.q.id)
            self.app.track("question_answer", self.cid, dict(rec, question_id=panel.q.id))
        self._stash()

    def _attempt_so_far(self):
        """(answers, wrong_first) of the attempt in progress: the finished questions plus the open one once it
        has a try or a hint, counted as wrong (leaving after a wrong try or a hint never gives a fresh first try)."""
        answers, wrong = dict(self.answers), list(self.wrong_first)
        p = self.panel
        if self.state == QUESTION and p is not None and not p.done and (p.attempts or p.hint_used):
            answers[p.q.id] = dict(p.answer_record, correct=False)
            if p.first_wrong:
                wrong.append(p.q.id)
        return answers, wrong

    def _stash(self):
        answers, wrong = self._attempt_so_far()
        if answers:
            self.app.session.save.stash_attempt(self.cid, self.loc.id, answers, wrong)

    def advance(self):
        if self.modal is not None:
            return
        if self.state == DIALOGUE:
            if self.typed < len(self._line_text()):
                self.typed = float(len(self._line_text()))
                return
            self.app.play("click")
            self.line += 1
            self.typed = 0.0
            if self.line >= len(self.loc.dialogue):
                self._goto(DOCUMENTS)
        elif self.state == DOCUMENTS:
            self.app.play("click")
            self.doc += 1
            self.scroll = 0.0
            if self.doc >= len(self.loc.documents):
                self._goto(EVENTS)
        elif self.state == EVENTS:
            self.app.play("click")
            self._goto(QUESTION)
        elif self.state == QUESTION:
            if self.panel is None or not self.panel.done:
                return
            self.qi += 1
            self._goto(QUESTION)
        elif self.state == REWARD:
            self.finish()

    def back_doc(self):
        if self.state == DOCUMENTS and self.doc > 0:
            self.doc -= 1
            self.scroll = 0.0
        elif self.state == EVENTS and self.loc.documents:
            self.state = DOCUMENTS
            self.doc = len(self.loc.documents) - 1
            self.scroll = 0.0

    def _record_review(self, save):
        """Review queue (Leitner): every question answered wrong on its first try enters box 1, exactly once per
        played attempt of the location, as before the "phải đủ chứng cứ" rule (a retry that is wrong first again
        counts once more; one that is right first adds nothing). The score is not touched by retries: only the
        first attempt's answer record is kept (SaveManager._keep_first_answers)."""
        if self.wrong_first:
            state = save.review
            for qid in self.wrong_first:
                state = review_logic.record_quest_wrong(state, qid)
            save.set_review(state)

    def _complete(self):
        if self.completed:
            return
        self.completed = True
        save = self.app.session.save
        self._record_review(save)
        save.complete_location(self.cid, self.loc.id, self.answers)
        self.app.track("location_complete", self.cid, {"location_id": self.loc.id, "run_id": self.run_id})
        self.app.play("fragment")

    def _fail(self):
        """Not every question ended correct: no fragment, the location stays available and gets the "!" state."""
        if self.attempt_saved:
            return
        self.attempt_saved = True
        save = self.app.session.save
        self._record_review(save)
        save.attempt_location(self.cid, self.loc.id, self.answers)
        self.failed = [q for q in self.questions if not self.answers.get(q.id, {}).get("correct")]
        self.fail_focus.index = 0
        self.app.play("wrong")

    def restart(self):
        """"Đọc lại tư liệu": play the location again from the documents (the dialogue is skipped); the options
        are reshuffled because the seed includes the new retry count."""
        if self.state != FAILED:
            return
        self.app.play("click")
        self.retry = self.app.session.save.location_attempts(self.cid, self.loc.id)
        self.qi = 0
        self.doc = 0
        self.panel = None
        self.answers = {}
        self.wrong_first = []
        self.failed = []
        self.attempt_saved = False
        self._goto(DOCUMENTS)

    def finish(self):
        if self.state == FAILED:
            self.app.toast(FAIL_MAP_TOAST % self.loc.name)
        self.app.scenes.pop()

    def abandon(self):
        """"Thoát" before the end: with answers already given the attempt counts as failed (settle_attempt)."""
        save = self.app.session.save
        if save.settle_attempt(self.cid) is not None:
            run = save.run(self.cid) or {}
            if self.loc.id in (run.get("completed_locations") or []):
                # every question had already ended correct (left before "Tiếp"): the fragment is earned
                self.app.toast("Nhận mảnh ghép: " + self.loc.fragment.name)
            else:
                self.app.toast(FAIL_MAP_TOAST % self.loc.name)
        self.app.scenes.pop()

    def _sources_target(self):
        """(title, refs, image records) listed by the sources overlay in the current state, or None."""
        if self.state == DOCUMENTS and self.doc < len(self.loc.documents):
            d = self.loc.documents[self.doc]
            rec = self._doc_image()
            recs = [rec] if rec is not None else []
            if not d.source_refs and not recs:
                return None
            return d.title, list(d.source_refs), recs
        if self.state == EVENTS and self.events:
            refs = unique_refs(self.events)
            recs = []
            for ev in self.events:
                vis = event_visual(ev, self.app.images)
                if vis is not None and vis[0] not in recs:
                    recs.append(vis[0])
            if not refs and not recs:
                return None
            return "Sự kiện đã phát hiện", refs, recs
        return None

    def _sync_sources_button(self):
        target = self._sources_target()
        self.btn_sources.enabled = target is not None
        self.btn_sources.label = sources_label(len(target[1]) if target else 0)
        self.btn_sources.rect = pygame.Rect(EVENTS_SOURCES_BTN if self.state == EVENTS else DOC_SOURCES_BTN)

    def open_sources(self):
        target = self._sources_target()
        if target is None or self.modal is not None:
            return
        from scenes.sources import SourcesScene

        title, refs, recs = target
        self.app.play("click")
        self.app.scenes.push(SourcesScene(self.app, title, refs, recs))

    def ask_exit(self):
        if self.state in (REWARD, FAILED):
            self.finish()
            return
        so_far = self._attempt_so_far()[0]
        if not so_far:
            msg = EXIT_TEXT
        elif unlocks.location_passed(so_far, [q.id for q in self.questions]):
            msg = EXIT_PASSED_TEXT
        else:
            msg = EXIT_SAVED_TEXT
        self.modal = Modal("Thoát địa điểm", msg, [("Ở lại", None), ("Thoát", self.abandon)], cancel=0)

    # ------------------------------------------------------------------ events

    def handle_event(self, ev):
        if self.modal is not None:
            self.modal.handle(ev)
            if not self.modal.open:
                self.modal = None
            return
        if ev.kind == inp.KEY_DOWN and ev.is_("back"):
            self.ask_exit()
            return
        if self.state == FAILED:
            self.fail_focus.handle(ev)
            return
        if self.state == QUESTION and self.panel is not None:
            self.panel.handle(ev)
            return
        if self.btn_next.handle(ev):
            return
        if self.state in (DOCUMENTS, EVENTS):
            if self.btn_prev.handle(ev):
                return
            self._sync_sources_button()
            if self.btn_sources.enabled and self.btn_sources.handle(ev):
                return
            if ev.kind == inp.KEY_DOWN and ev.is_("sources"):
                self.open_sources()
                return
        if ev.kind == inp.KEY_DOWN:
            if ev.is_("confirm") or ev.is_("interact"):
                self.advance()
            elif self.state in (DOCUMENTS, EVENTS):
                if ev.is_("up"):
                    self.scroll -= 40
                elif ev.is_("down"):
                    self.scroll += 40
                elif ev.is_("page_up"):
                    self.scroll -= 300
                elif ev.is_("page_down"):
                    self.scroll += 300
                elif ev.is_("left"):
                    self.back_doc()
                elif ev.is_("right"):
                    self.advance()
            return
        if ev.kind == inp.WHEEL and self.state in (DOCUMENTS, EVENTS):
            self.scroll -= ev.wheel * 40
        elif ev.kind == inp.POINTER_DOWN:
            if self.state == DIALOGUE and ev.pos[1] < 620:
                self.advance()
            elif self.state in (DOCUMENTS, EVENTS):
                self._drag_y = ev.pos[1]
        elif ev.kind == inp.POINTER_MOVE and self._drag_y is not None:
            self.scroll -= ev.pos[1] - self._drag_y
            self._drag_y = ev.pos[1]
        elif ev.kind == inp.POINTER_UP:
            self._drag_y = None

    # ------------------------------------------------------------------ frame

    def update(self, dt):
        if self.state == DIALOGUE:
            self.typed = min(float(len(self._line_text())), self.typed + TYPE_SPEED * dt)
        elif self.state == REWARD:
            self.reward_t += dt
        elif self.state == QUESTION and self.panel is not None:
            self.panel.update(dt)
        self.scroll = max(0.0, min(self.scroll, float(self._max_scroll())))

    def _max_scroll(self):
        if self.state == DOCUMENTS and self.doc < len(self.loc.documents):
            d = self.loc.documents[self.doc]
            body, _image = self._doc_layout()
            return max(0, text.wrapped_height(d.body, theme.FONT_BODY, body.w) - body.h)
        if self.state == EVENTS:
            return max(0, self._events_height() - EVENTS_AREA.h)
        return 0

    def _events_height(self):
        images = self.app.images
        total = 0
        for ev in self.events:
            total += event_card_height(self.content, ev, EVENTS_AREA.w, card_visual(ev, images)) + 16
        return max(0, total - 16)

    # ------------------------------------------------------------------ images

    def _featured(self):
        """(character name, portrait Surface) of the location's featured historical figure, or None."""
        lib = self.app.images
        found = featured_character(self.chapter, self.loc, lib)
        if found is None:
            return None
        cid, rec = found
        img = lib.surface(rec, PORTRAIT_SIZE, "cover")
        ch = self.content.characters.get(cid)
        if img is None or ch is None:
            return None
        return ch.name, img

    def _doc_image(self):
        if self.doc >= len(self.loc.documents):
            return None
        return self.app.images.get("location", self.loc.id, "document", self.doc)

    def _doc_layout(self):
        """(body_rect, image_rect or None) of the current document card."""
        rec = self._doc_image()
        if rec is None or self.app.images.surface(rec, DOC_IMAGE_SIZE, "contain") is None:
            return pygame.Rect(DOC_CARD.x + 24, DOC_BODY_TOP, 980, DOC_BODY_H), None
        image = pygame.Rect(DOC_CARD.right - 24 - DOC_IMAGE_SIZE[0], DOC_BODY_TOP, *DOC_IMAGE_SIZE)
        body = pygame.Rect(DOC_CARD.x + 24, DOC_BODY_TOP, image.x - 36 - (DOC_CARD.x + 24), DOC_BODY_H)
        return body, image

    def _steps(self):
        """[(label, "done" | "current" | "todo")] of the header step indicator; EVENTS counts as the documents
        step, FAILED replaces the reward step with "Chưa đủ chứng cứ"."""
        now = {EVENTS: DOCUMENTS, FAILED: REWARD}.get(self.state, self.state)
        cur = [state for state, _ in STEP_LABELS].index(now)
        steps = []
        for i, (state, label) in enumerate(STEP_LABELS):
            if state == REWARD and self.state == FAILED:
                label = FAIL_TITLE
            steps.append((label, "done" if i < cur else "current" if i == cur else "todo"))
        return steps

    def _subtitle(self):
        return STEP_SEP.join(label for label, _ in self._steps())

    def draw(self, surf):
        draw_background(surf)
        backdrop = self.app.images.background(self.loc.id, surf.get_size())
        if backdrop is not None:
            surf.blit(backdrop, (0, 0))  # already darkened by theme.BG_IMAGE_OVERLAY; panels stay opaque
        draw_header(surf, self.loc.name, None, self.app)
        draw_steps(surf, self._steps())
        if self.state in (DOCUMENTS, EVENTS):
            self._sync_sources_button()
        getattr(self, "_draw_" + self.state)(surf)
        if self.state in (DOCUMENTS, EVENTS) and self.btn_sources.enabled:
            self.btn_sources.draw(surf)
        if self.state not in (QUESTION, FAILED):
            self.btn_next.draw(surf, focused=True)
        if self.state in (DOCUMENTS, EVENTS) and (self.doc > 0 or self.state == EVENTS):
            self.btn_prev.draw(surf)
        hint = "Esc: thoát địa điểm"
        if self.state == FAILED:
            hint = "Tab / mũi tên: chọn nút · Enter: chọn · Esc: về bản đồ"
        if self.state in (DOCUMENTS, EVENTS) and self.btn_sources.enabled:
            hint += " · " + SOURCES_HINT
        text.draw(surf, hint, (640, 704), theme.FONT_SMALL, theme.TEXT_MUTED, anchor="center")
        if self.modal is not None:
            self.modal.draw(surf)

    def _draw_npc_initials(self, surf, portrait):
        """Fallback when the drawn portrait is unavailable: silhouette + initials."""
        cx = portrait.centerx
        pygame.draw.ellipse(surf, theme.BUTTON, pygame.Rect(cx - 80, portrait.y + 170, 160, 140))
        pygame.draw.circle(surf, theme.BUTTON_HOVER, (cx, portrait.y + 110), 62)
        pygame.draw.circle(surf, theme.BORDER, (cx, portrait.y + 110), 62, 2)
        text.draw(surf, initials(self.loc.npc.name), (cx, portrait.y + 110), theme.FONT_TITLE, theme.ACCENT, "bold",
                  anchor="center")

    def _draw_dialogue(self, surf):
        portrait = draw_panel(surf, NPC_PANEL)
        art = npc_portrait.portrait(self.loc.npc, NPC_ART.size)
        if art is not None:
            surf.blit(art, NPC_ART)
            pygame.draw.rect(surf, theme.BORDER, NPC_ART, 1, border_radius=npc_portrait.RADIUS)
        else:
            self._draw_npc_initials(surf, portrait)
        text.draw_wrapped(surf, self.loc.npc.name, pygame.Rect(100, 444, 240, 60), theme.FONT_BODY, theme.TEXT, "bold",
                          align="center")
        text.draw_wrapped(surf, self.loc.npc.title, pygame.Rect(100, 504, 240, 80), theme.FONT_SMALL, theme.TEXT_MUTED,
                          align="center")
        box = draw_panel(surf, (370, 130, 810, 460))
        featured = self._featured()
        text_w = box.w - 48
        if featured is not None:
            name, img = featured
            text_w -= PORTRAIT_SIDE
            frame = pygame.Rect(box.right - 24 - PORTRAIT_SIZE[0], box.y + 20, *PORTRAIT_SIZE)
            pygame.draw.rect(surf, theme.BG_DEEP, frame)
            surf.blit(img, img.get_rect(center=frame.center))
            pygame.draw.rect(surf, theme.BORDER, frame, 1)
            text.draw_wrapped(surf, name, pygame.Rect(frame.x, frame.bottom + 8, frame.w, 80), theme.FONT_SMALL,
                              theme.TEXT, "bold", align="center")
        if self.line < len(self.loc.dialogue):
            line = self.loc.dialogue[self.line]
            speaker = text.wrap(line.speaker, theme.FONT_BODY, text_w, "bold")[0]
            text.draw(surf, speaker, (box.x + 24, box.y + 20), theme.FONT_BODY, theme.ACCENT, "bold")
            shown = line.text[: int(self.typed)]
            text.draw_wrapped(surf, shown, pygame.Rect(box.x + 24, box.y + 60, text_w, box.h - 110),
                              theme.FONT_BODY, theme.TEXT)
            text.draw(surf, "Lời thoại %d/%d" % (self.line + 1, len(self.loc.dialogue)), (box.x + 24, box.bottom - 40),
                      theme.FONT_SMALL, theme.TEXT_MUTED)

    def _draw_documents(self, surf):
        if self.doc >= len(self.loc.documents):
            return
        d = self.loc.documents[self.doc]
        card = draw_panel(surf, DOC_CARD)
        text.draw(surf, "Tư liệu %d/%d" % (self.doc + 1, len(self.loc.documents)), (card.right - 24, card.y + 18),
                  theme.FONT_SMALL, theme.TEXT_MUTED, anchor="topright")
        text.draw_wrapped(surf, d.title, pygame.Rect(card.x + 24, card.y + 16, card.w - 200, 70), theme.FONT_HEADING,
                          theme.ACCENT, "bold")
        body, image_rect = self._doc_layout()
        if image_rect is not None:
            self._draw_doc_image(surf, self._doc_image(), image_rect)
        full = text.draw_wrapped(surf, d.body, body, theme.FONT_BODY, theme.TEXT, scroll=self.scroll)
        if full > body.h:
            track_x = card.right - 30 if image_rect is None else body.right + 6
            track = pygame.Rect(track_x, body.y, 6, body.h)
            pygame.draw.rect(surf, theme.BG_DEEP, track, border_radius=3)
            frac = body.h / float(full)
            thumb = pygame.Rect(track.x, track.y + int((track.h - track.h * frac) * self.scroll / max(1, full - body.h)),
                                6, max(20, int(track.h * frac)))
            pygame.draw.rect(surf, theme.ACCENT, thumb, border_radius=3)
        # The sources are not listed here: the "Nguồn (n) – phím N" button (drawn by draw()) opens the full list.

    def _draw_doc_image(self, surf, rec, rect):
        """Document image (contain, centred on BG_DEEP, framed) with a one-line attribution caption below:
        "Ảnh: <author> · <license>" (the license always stays visible; the full credit is in the sources list)."""
        pygame.draw.rect(surf, theme.BG_DEEP, rect)
        img = self.app.images.surface(rec, rect.size, "contain")
        if img is not None:
            surf.blit(img, img.get_rect(center=rect.center))
        pygame.draw.rect(surf, theme.BORDER, rect, 1)
        text.draw(surf, caption_line(rec, rect.w), (rect.x, rect.bottom + 6), theme.FONT_SMALL, theme.TEXT_MUTED)

    def _draw_events(self, surf):
        area = pygame.Rect(100, 110, 1080, 510)
        text.draw(surf, "Bạn đã phát hiện sự kiện mới", (area.x, area.y), theme.FONT_HEADING, theme.ACCENT, "bold")
        clip = EVENTS_AREA
        images = self.app.images
        y = clip.y - self.scroll
        for ev in self.events:
            h = draw_event_card(surf, self.content, ev, pygame.Rect(clip), clip.y - y, images=images)
            y += h + 16

    def _draw_question(self, surf):
        if self.panel is not None:
            label = "Câu hỏi %d/%d" % (self.qi + 1, len(self.questions))
            if self.retry:
                label = "Điều tra lại (lần %d) · %s" % (self.retry + 1, label)
            text.draw(surf, label, (1180, 86), theme.FONT_SMALL, theme.TEXT_MUTED, anchor="topright")
            self.panel.draw(surf)

    def _draw_failed(self, surf):
        """"Chưa đủ chứng cứ": the wrong questions with their correct answers, the advice and two buttons."""
        card = draw_panel(surf, FAIL_CARD, border=theme.ATTEMPT)
        mark = (card.x + 52, card.y + 46)
        pygame.draw.circle(surf, theme.ATTEMPT, mark, 26)
        pygame.draw.circle(surf, theme.TEXT_DARK, mark, 26, 2)
        draw_icon(surf, "alert", mark, 34, theme.TEXT_DARK, 5)
        text.draw(surf, FAIL_TITLE, (card.x + 94, card.y + 24), theme.FONT_TITLE, theme.ATTEMPT_TEXT, "bold")
        n_wrong, n_all = len(self.failed), len(self.questions)
        summary = "Bạn trả lời sai %d/%d câu nên chưa nhận được mảnh ghép \"%s\"." % (n_wrong, n_all,
                                                                                    self.loc.fragment.name)
        y = card.y + 84
        y += text.draw_wrapped(surf, summary, pygame.Rect(card.x + 32, y, card.w - 64, 64), theme.FONT_BODY,
                               theme.TEXT) + 10
        bottom = card.bottom - 150
        x, w = card.x + 72, card.w - 104
        lh = text.line_height(theme.FONT_SMALL) + 2
        shown = 0
        for q in self.failed:
            prompt = clamp_lines(q.prompt, theme.FONT_SMALL, w, 2, "bold")
            answer = clamp_lines("Đáp án đúng: " + correct_answer_text(q), theme.FONT_SMALL, w, 2)
            h = (len(prompt) + len(answer)) * lh + 12
            if y + h > bottom:
                break
            draw_icon(surf, "cross", (card.x + 46, y + lh // 2), 18, theme.DANGER_TEXT)
            for line in prompt:
                text.draw(surf, line, (x, y), theme.FONT_SMALL, theme.TEXT, "bold")
                y += lh
            for line in answer:
                text.draw(surf, line, (x, y), theme.FONT_SMALL, theme.SUCCESS_TEXT)
                y += lh
            y += 12
            shown += 1
        if shown < n_wrong:
            text.draw(surf, "… và %d câu khác" % (n_wrong - shown), (x, y), theme.FONT_SMALL, theme.TEXT_MUTED)
        text.draw_wrapped(surf, FAIL_ADVICE + " Địa điểm vẫn mở, được đánh dấu ! trên bản đồ.",
                          pygame.Rect(card.x + 32, card.bottom - 140, card.w - 64, 60), theme.FONT_BODY,
                          theme.ACCENT, "bold")
        self.fail_focus.draw(surf)

    def _draw_reward(self, surf):
        card = draw_panel(surf, (240, 120, 800, 500))
        cx, cy = card.centerx, card.y + 170
        t = self.reward_t
        grow = min(1.0, t / 0.6)
        for i in range(12):
            a = t * 0.8 + i * math.pi / 6
            r1, r2 = 70 * grow, (110 + 10 * math.sin(t * 3 + i)) * grow
            pygame.draw.line(surf, theme.ACCENT, (cx + r1 * math.cos(a), cy + r1 * math.sin(a)),
                             (cx + r2 * math.cos(a), cy + r2 * math.sin(a)), 3)
        size = int(110 * grow * (1 + 0.06 * math.sin(t * 5)))
        if size > 4:
            draw_icon(surf, "fragment", (cx, cy), size, theme.ACCENT)
        frag = self.loc.fragment
        text.draw(surf, "Nhận mảnh ghép: " + frag.name, (cx, card.y + 300), theme.FONT_HEADING, theme.TEXT, "bold",
                  anchor="center")
        text.draw_wrapped(surf, frag.description, pygame.Rect(card.x + 40, card.y + 340, card.w - 80, 140),
                          theme.FONT_BODY, theme.TEXT_MUTED, align="center")
