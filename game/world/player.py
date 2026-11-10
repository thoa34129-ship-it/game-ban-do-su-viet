"""Player (§B11.4): 260 px/s, axis-separated movement on the land mask, click-to-move waypoints.

Drawn as the code-drawn chibi "nhà sử học trẻ" of ui/sprites.py (indigo short jacket, deep-red head cloth,
satchel): 4 directions, a 4-frame walk cycle driven by the distance walked (one frame per sprites.STRIDE_PX) and a
breathing idle driven by dt. Facing follows the real displacement (coast sliding faces the way the player actually
moves) or, when blocked, the intent (keyboard vector or next path waypoint), with hysteresis on diagonals.
Footstep SFX on every 2nd walk frame (every 60 px)."""

import math

import pygame

from logic.geo import is_land, nearest_land
from ui import sprites, theme

SPEED = 260.0
RADIUS = 10
FRAME_W, FRAME_H = sprites.FRAME_W, sprites.FRAME_H
DIRECTIONS = sprites.DIRECTIONS
FOOT_DY = 2          # screen px between the player position and the sprite's feet
RING_SIZE = (26, 10)


def frames():
    """The walk frames of the player sprite per direction (cached by ui.sprites)."""
    return {d: [sprites.frame(sprites.PLAYER_KEY, d, "walk", i) for i in range(sprites.WALK_FRAMES)]
            for d in DIRECTIONS}


class Player:
    def __init__(self, pos, mask, on_step=None):
        self.x, self.y = float(pos[0]), float(pos[1])
        self.mask = mask
        self.on_step = on_step       # footstep callback
        self.path = []
        self.direction = "down"
        self.moving = False
        self.walk_dist = 0.0         # px walked since the player last stood still (drives the walk frame)
        self.idle_t = 0.0            # s stood still (drives the breathing frame)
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
        self.direction = sprites.facing_for(dx, dy, self.direction)

    def face_towards(self, pos):
        """Turn towards a world point (e.g. the NPC the player is talking to); no hysteresis."""
        dx, dy = pos[0] - self.x, pos[1] - self.y
        if math.hypot(dx, dy) > 1e-6:
            self.direction = sprites.facing_for(dx, dy, None)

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
        return moved

    def update(self, dt, move_vec=(0, 0)):
        bx, by = self.x, self.y
        intent = None
        if move_vec[0] or move_vec[1]:
            self.path = []
            intent = (move_vec[0], move_vec[1])
            self.move(move_vec[0], move_vec[1], dt)
        elif self.path:
            tx, ty = self.path[0]
            dx, dy = tx - self.x, ty - self.y
            intent = (dx, dy)
            dist = math.hypot(dx, dy)
            step = SPEED * dt
            if dist <= step:
                if is_land(self.mask, tx, ty):
                    self.x, self.y = tx, ty
                self.path.pop(0)
            elif not self.move(dx, dy, dt, check_radius=False):
                self.path = []  # blocked: give up instead of pushing against the coast
        mdx, mdy = self.x - bx, self.y - by
        moved_px = math.hypot(mdx, mdy)
        self.moving = moved_px > 0.01
        if self.moving:
            self._face(mdx, mdy)
        elif intent is not None:
            self._face(intent[0], intent[1])   # pushing into the sea still turns the character
        if self.moving:
            self.idle_t = 0.0
            before = self.frame
            self.walk_dist += moved_px
            self.frame = sprites.walk_index(self.walk_dist)
            if self.frame != before and self.frame % 2 == 0 and self.on_step is not None:
                self.on_step()
        else:
            self.walk_dist = 0.0
            self.frame = 0
            self.idle_t += dt

    def snap_to_land(self, max_cells=6):
        p = nearest_land(self.mask, self.x, self.y, max_cells)
        if p is not None:
            self.x, self.y = p

    def image(self):
        if self.moving:
            return sprites.frame(sprites.PLAYER_KEY, self.direction, "walk", self.frame)
        return sprites.frame(sprites.PLAYER_KEY, self.direction, "idle", sprites.idle_index(self.idle_t))

    def draw(self, surf, camera):
        sx, sy = camera.to_screen((self.x, self.y))
        fx, fy = int(round(sx)), int(round(sy)) + FOOT_DY
        sh = sprites.shadow()
        surf.blit(sh, sh.get_rect(center=(fx, fy)))
        ring = pygame.Rect(0, 0, RING_SIZE[0], RING_SIZE[1])
        ring.center = (fx, fy)
        pygame.draw.ellipse(surf, theme.ACCENT, ring, 2)
        surf.blit(self.image(), (fx - int(sprites.FEET[0]), fy - int(sprites.FEET[1])))
