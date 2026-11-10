"""InputMap (§B11.1): pygame events -> InputEvent with named actions.

Actions: move_up/down/left/right (WASD + arrows, also tracked as held keys), up/down/left/right (arrow keys,
UI navigation), interact (E/Enter/Space), confirm (Enter/Space), back (Esc), hint (H), tab / tab_prev,
timeline (T), sources (N: open the sources list of a document / event card), dossier (J: hồ sơ điều tra trên bản đồ),
remove (Backspace/Delete),
digits 1-9 (InputEvent.digit).
Pointer events from MOUSE* and FINGER* are unified into pointer_down / pointer_move / pointer_up in logical
1280x720 coordinates; mouse events synthesized from touch are ignored so a tap is reported once.
"""

import pygame

from core import config

KEY_DOWN = "key_down"
KEY_UP = "key_up"
POINTER_DOWN = "pointer_down"
POINTER_UP = "pointer_up"
POINTER_MOVE = "pointer_move"
WHEEL = "wheel"
QUIT = "quit"
FOCUS_LOST = "focus_lost"

MOVE_ACTIONS = ("move_up", "move_down", "move_left", "move_right")

KEY_ACTIONS = {
    pygame.K_w: ("move_up",),
    pygame.K_s: ("move_down",),
    pygame.K_a: ("move_left",),
    pygame.K_d: ("move_right",),
    pygame.K_UP: ("move_up", "up"),
    pygame.K_DOWN: ("move_down", "down"),
    pygame.K_LEFT: ("move_left", "left"),
    pygame.K_RIGHT: ("move_right", "right"),
    pygame.K_e: ("interact",),
    pygame.K_RETURN: ("interact", "confirm"),
    pygame.K_KP_ENTER: ("interact", "confirm"),
    pygame.K_SPACE: ("interact", "confirm"),
    pygame.K_ESCAPE: ("back",),
    pygame.K_h: ("hint",),
    pygame.K_TAB: ("tab",),
    pygame.K_t: ("timeline",),
    pygame.K_n: ("sources",),
    pygame.K_j: ("dossier",),
    pygame.K_BACKSPACE: ("remove",),
    pygame.K_DELETE: ("remove",),
    pygame.K_PAGEUP: ("page_up",),
    pygame.K_PAGEDOWN: ("page_down",),
}

DIGIT_KEYS = {getattr(pygame, "K_%d" % i): i for i in range(1, 10)}
DIGIT_KEYS.update({getattr(pygame, "K_KP%d" % i): i for i in range(1, 10) if hasattr(pygame, "K_KP%d" % i)})


class InputEvent:
    __slots__ = ("kind", "actions", "key", "digit", "pos", "button", "wheel", "touch", "shift")

    def __init__(self, kind, actions=(), key=None, digit=None, pos=None, button=1, wheel=0, touch=False, shift=False):
        self.kind = kind
        self.actions = frozenset(actions)
        self.key = key
        self.digit = digit
        self.pos = pos
        self.button = button
        self.wheel = wheel
        self.touch = touch
        self.shift = shift

    def is_(self, action):
        return action in self.actions

    @property
    def is_pointer(self):
        return self.kind in (POINTER_DOWN, POINTER_UP, POINTER_MOVE)

    def __repr__(self):
        return "InputEvent(%s, %s, pos=%s)" % (self.kind, sorted(self.actions), self.pos)


class InputMap:
    def __init__(self, size=config.SCREEN_SIZE):
        self.size = size
        self._held_keys = set()
        self.pointer_pos = (0, 0)
        self.pointer_pressed = False
        self.last_touch = False
        self._finger = None

    # ------------------------------------------------------------ held movement

    def held(self, action):
        return any(action in KEY_ACTIONS.get(k, ()) for k in self._held_keys)

    def move_vector(self):
        dx = (1 if self.held("move_right") else 0) - (1 if self.held("move_left") else 0)
        dy = (1 if self.held("move_down") else 0) - (1 if self.held("move_up") else 0)
        return dx, dy

    def reset(self):
        self._held_keys.clear()
        self.pointer_pressed = False
        self._finger = None

    # ------------------------------------------------------------ translation

    def _finger_pos(self, e):
        return (int(float(e.x) * self.size[0]), int(float(e.y) * self.size[1]))

    def process(self, e):
        t = e.type
        if t == pygame.QUIT:
            return InputEvent(QUIT)
        if t == pygame.KEYDOWN:
            key = e.key
            self._held_keys.add(key)
            shift = bool(getattr(e, "mod", 0) & pygame.KMOD_SHIFT)
            actions = list(KEY_ACTIONS.get(key, ()))
            if key == pygame.K_TAB and shift:
                actions = ["tab_prev"]
            self.last_touch = False
            return InputEvent(KEY_DOWN, actions, key=key, digit=DIGIT_KEYS.get(key), shift=shift)
        if t == pygame.KEYUP:
            self._held_keys.discard(e.key)
            return InputEvent(KEY_UP, KEY_ACTIONS.get(e.key, ()), key=e.key)
        if t in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP, pygame.MOUSEMOTION):
            if getattr(e, "touch", False):
                return None  # the FINGER* event already reported this tap
            pos = tuple(int(v) for v in e.pos)
            self.pointer_pos = pos
            if t == pygame.MOUSEMOTION:
                return InputEvent(POINTER_MOVE, pos=pos)
            if e.button not in (1, 3):
                return None  # wheel buttons 4/5 come as MOUSEWHEEL too
            self.last_touch = False
            if t == pygame.MOUSEBUTTONDOWN:
                self.pointer_pressed = True
                return InputEvent(POINTER_DOWN, pos=pos, button=e.button)
            self.pointer_pressed = False
            return InputEvent(POINTER_UP, pos=pos, button=e.button)
        if t in (pygame.FINGERDOWN, pygame.FINGERUP, pygame.FINGERMOTION):
            fid = getattr(e, "finger_id", 0)
            if t == pygame.FINGERDOWN:
                if self._finger is not None:
                    return None  # only the first finger acts as the pointer
                self._finger = fid
            elif fid != self._finger:
                return None
            pos = self._finger_pos(e)
            self.pointer_pos = pos
            self.last_touch = True
            if t == pygame.FINGERDOWN:
                self.pointer_pressed = True
                return InputEvent(POINTER_DOWN, pos=pos, touch=True)
            if t == pygame.FINGERUP:
                self.pointer_pressed = False
                self._finger = None
                return InputEvent(POINTER_UP, pos=pos, touch=True)
            return InputEvent(POINTER_MOVE, pos=pos, touch=True)
        if t == pygame.MOUSEWHEEL:
            return InputEvent(WHEEL, pos=self.pointer_pos, wheel=int(getattr(e, "y", 0)))
        if t == getattr(pygame, "WINDOWFOCUSLOST", -1):
            self.reset()
            return InputEvent(FOCUS_LOST)
        return None
