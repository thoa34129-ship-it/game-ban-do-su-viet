"""Camera (§B11.4): follows a target with lerp 8*dt and stays inside the world bounds."""

import pygame

LERP = 8.0


class Camera:
    def __init__(self, view_w, view_h, world_w, world_h):
        self.view_w = view_w
        self.view_h = view_h
        self.world_w = world_w
        self.world_h = world_h
        self.x = 0.0
        self.y = 0.0

    def _clamp(self):
        self.x = max(0.0, min(self.x, float(max(0, self.world_w - self.view_w))))
        self.y = max(0.0, min(self.y, float(max(0, self.world_h - self.view_h))))

    def snap(self, target):
        self.x = target[0] - self.view_w / 2.0
        self.y = target[1] - self.view_h / 2.0
        self._clamp()

    def update(self, target, dt):
        tx = target[0] - self.view_w / 2.0
        ty = target[1] - self.view_h / 2.0
        k = min(1.0, LERP * dt)
        self.x += (tx - self.x) * k
        self.y += (ty - self.y) * k
        self._clamp()

    @property
    def rect(self):
        return pygame.Rect(int(self.x), int(self.y), self.view_w, self.view_h)

    def to_screen(self, pos):
        return (pos[0] - int(self.x), pos[1] - int(self.y))

    def to_world(self, pos):
        return (pos[0] + int(self.x), pos[1] + int(self.y))
