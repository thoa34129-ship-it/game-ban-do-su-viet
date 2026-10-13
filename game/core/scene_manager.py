"""Scene stack with push / pop / replace / reset and a 0.25 s fade (§B11.1).

Operations requested while a scene handles an event or updates are queued and applied right after that call,
so the stack never changes while it is being iterated.
"""

import pygame

FADE_S = 0.25


class SceneManager:
    def __init__(self):
        self.stack = []
        self._ops = []
        self.fade = 0.0
        self._fade_surf = None

    @property
    def top(self):
        return self.stack[-1] if self.stack else None

    def push(self, scene):
        self._ops.append(("push", (scene,)))

    def pop(self):
        self._ops.append(("pop", ()))

    def replace(self, scene):
        self._ops.append(("replace", (scene,)))

    def reset(self, *scenes):
        self._ops.append(("reset", scenes))

    def _enter(self, scene):
        self.stack.append(scene)
        scene.on_enter()
        if not scene.overlay:
            self.fade = FADE_S

    def _exit_top(self):
        scene = self.stack.pop()
        scene.on_exit()

    def apply(self):
        guard = 0
        while self._ops and guard < 50:
            guard += 1
            op, args = self._ops.pop(0)
            if op == "push":
                self._enter(args[0])
            elif op == "pop":
                if self.stack:
                    self._exit_top()
                if self.stack:
                    self.stack[-1].on_resume()
            elif op == "replace":
                if self.stack:
                    self._exit_top()
                self._enter(args[0])
            elif op == "reset":
                while self.stack:
                    self._exit_top()
                for scene in args:
                    self._enter(scene)

    def handle_event(self, ev):
        if self.top is not None:
            self.top.handle_event(ev)
        self.apply()

    def update(self, dt):
        if self.top is not None:
            self.top.update(dt)
        self.apply()
        self.fade = max(0.0, self.fade - dt)

    def draw(self, surf):
        if not self.stack:
            return
        i = len(self.stack) - 1
        while i > 0 and self.stack[i].overlay:
            i -= 1
        for scene in self.stack[i:]:
            scene.draw(surf)
        if self.fade > 0:
            if self._fade_surf is None or self._fade_surf.get_size() != surf.get_size():
                self._fade_surf = pygame.Surface(surf.get_size())
                self._fade_surf.fill((0, 0, 0))
            self._fade_surf.set_alpha(int(255 * self.fade / FADE_S))
            surf.blit(self._fade_surf, (0, 0))
