"""Player (§B11.4): 260 px/s, axis-separated movement on the land mask, click-to-move waypoints, procedural
4 directions x 4 frames sprite of 32x40 px (áo nâu, khăn đầu rìu, quần đen), 8 fps walk cycle, footstep SFX
on every 2nd walk frame."""

import math

import pygame

from logic.geo import is_land, nearest_land

SPEED = 260.0
RADIUS = 10
FRAME_W, FRAME_H = 32, 40
WALK_FPS = 8.0
DIRECTIONS = ("down", "left", "right", "up")

OUTLINE = (30, 22, 16)
SKIN = (238, 202, 160)
SHIRT = (126, 82, 46)        # áo nâu
SHIRT_DARK = (98, 62, 34)
TROUSERS = (34, 32, 36)      # quần đen
SCARF = (164, 52, 38)        # khăn đầu rìu
EYE = (40, 30, 24)

_FRAMES = None


def _frame(direction, i):
    s = pygame.Surface((FRAME_W, FRAME_H), pygame.SRCALPHA)
    swing = (0, 3, 0, -3)[i]
    side = direction in ("left", "right")
    # legs
    if side:
        legs = [pygame.Rect(12 + swing, 28, 5, 10), pygame.Rect(16 - swing, 28, 5, 10)]
    else:
        legs = [pygame.Rect(10, 28, 5, 10 - max(0, swing)), pygame.Rect(17, 28, 5, 10 - max(0, -swing))]
    for leg in legs:
        pygame.draw.rect(s, TROUSERS, leg)
        pygame.draw.rect(s, OUTLINE, leg, 1)
    # body (áo nâu)
    body = pygame.Rect(8, 15, 16, 15) if not side else pygame.Rect(10, 15, 12, 15)
    pygame.draw.rect(s, SHIRT, body, border_radius=4)
    pygame.draw.rect(s, OUTLINE, body, 1, border_radius=4)
    pygame.draw.line(s, SHIRT_DARK, (body.centerx, body.top + 2), (body.centerx, body.bottom - 2), 1)
    # arms
    if side:
        arm = pygame.Rect(body.centerx - 2 - swing, 17, 4, 10)
        pygame.draw.rect(s, SHIRT_DARK, arm)
        pygame.draw.rect(s, OUTLINE, arm, 1)
    else:
        for ax, sw in ((body.left - 4, swing), (body.right, -swing)):
            arm = pygame.Rect(ax, 17 + max(0, sw) // 2, 4, 10)
            pygame.draw.rect(s, SHIRT_DARK, arm)
            pygame.draw.rect(s, OUTLINE, arm, 1)
    # head
    pygame.draw.circle(s, SKIN, (16, 10), 7)
    pygame.draw.circle(s, OUTLINE, (16, 10), 7, 1)
    # khăn (head scarf band + knot)
    pygame.draw.rect(s, SCARF, pygame.Rect(9, 3, 14, 5), border_top_left_radius=5, border_top_right_radius=5)
    pygame.draw.rect(s, OUTLINE, pygame.Rect(9, 3, 14, 5), 1, border_top_left_radius=5, border_top_right_radius=5)
    if direction == "left":
        pygame.draw.polygon(s, SCARF, [(22, 5), (27, 3), (26, 9)])
    elif direction == "right":
        pygame.draw.polygon(s, SCARF, [(10, 5), (5, 3), (6, 9)])
    elif direction == "down":
        pygame.draw.polygon(s, SCARF, [(22, 4), (26, 1), (26, 7)])
    else:
        pygame.draw.rect(s, SCARF, pygame.Rect(10, 6, 12, 6))
    # face
    if direction == "down":
        pygame.draw.circle(s, EYE, (13, 11), 1)
        pygame.draw.circle(s, EYE, (19, 11), 1)
    elif direction == "left":
        pygame.draw.circle(s, EYE, (12, 11), 1)
    elif direction == "right":
        pygame.draw.circle(s, EYE, (20, 11), 1)
    return s


def frames():
    global _FRAMES
    if _FRAMES is None:
        _FRAMES = {d: [_frame(d, i) for i in range(4)] for d in DIRECTIONS}
    return _FRAMES


class Player:
    def __init__(self, pos, mask, on_step=None):
        self.x, self.y = float(pos[0]), float(pos[1])
        self.mask = mask
        self.on_step = on_step       # footstep callback
        self.path = []
        self.direction = "down"
        self.moving = False
        self._anim = 0.0
        self.frame = 0

    @property
    def pos(self):
        return (self.x, self.y)

    def place(self, pos):
        self.x, self.y = float(pos[0]), float(pos[1])
        self.path = []

    def set_path(self, waypoints):
        self.path = [tuple(p) for p in (waypoints or [])]

    def _free(self, x, y, dx, dy):
        if not is_land(self.mask, x, y):
            return False
        if dx or dy:
            n = math.hypot(dx, dy)
            return is_land(self.mask, x + dx / n * RADIUS, y + dy / n * RADIUS)
        return True

    def _face(self, dx, dy):
        if abs(dx) > abs(dy):
            self.direction = "right" if dx > 0 else "left"
        elif dy:
            self.direction = "down" if dy > 0 else "up"

    def move(self, dx, dy, dt, check_radius=True):
        """Axis-separated step: try x, then y; an axis whose target is not land is rejected (coast sliding)."""
        length = math.hypot(dx, dy)
        if length == 0:
            return False
        vx, vy = dx / length * SPEED * dt, dy / length * SPEED * dt
        moved = False
        nx = self.x + vx
        if vx and (self._free(nx, self.y, vx, 0) if check_radius else is_land(self.mask, nx, self.y)):
            self.x = nx
            moved = True
        ny = self.y + vy
        if vy and (self._free(self.x, ny, 0, vy) if check_radius else is_land(self.mask, self.x, ny)):
            self.y = ny
            moved = True
        self._face(dx, dy)
        return moved

    def update(self, dt, move_vec=(0, 0)):
        moved = False
        if move_vec[0] or move_vec[1]:
            self.path = []
            moved = self.move(move_vec[0], move_vec[1], dt)
        elif self.path:
            tx, ty = self.path[0]
            dx, dy = tx - self.x, ty - self.y
            dist = math.hypot(dx, dy)
            step = SPEED * dt
            if dist <= step:
                if is_land(self.mask, tx, ty):
                    self.x, self.y = tx, ty
                self.path.pop(0)
                self._face(dx, dy)
                moved = True
            else:
                moved = self.move(dx, dy, dt, check_radius=False)
                if not moved:
                    self.path = []  # blocked: give up instead of pushing against the coast
        self.moving = moved
        if moved:
            before = int(self._anim)
            self._anim += dt * WALK_FPS
            self.frame = int(self._anim) % 4
            if int(self._anim) != before and self.frame % 2 == 0 and self.on_step is not None:
                self.on_step()
        else:
            self._anim = 0.0
            self.frame = 0

    def snap_to_land(self, max_cells=6):
        p = nearest_land(self.mask, self.x, self.y, max_cells)
        if p is not None:
            self.x, self.y = p

    def draw(self, surf, camera):
        sx, sy = camera.to_screen((self.x, self.y))
        shadow = pygame.Rect(0, 0, 22, 8)
        shadow.center = (int(sx), int(sy) + 1)
        pygame.draw.ellipse(surf, (20, 24, 20), shadow)
        img = frames()[self.direction][self.frame if self.moving else 0]
        surf.blit(img, (int(sx) - FRAME_W // 2, int(sy) - FRAME_H + 3))
