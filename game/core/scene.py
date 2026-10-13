"""Scene base class (§B11.1): handle_event / update(dt) / draw(surf) / on_enter / on_exit / on_resume.

Scenes never block: every wait is a state that is checked again in the next update() call.
"""


class Scene:
    overlay = False       # True: the scene below is drawn first (dialogs)
    active_time = False   # True: time spent here counts as active play time of the current chapter run

    def __init__(self, app):
        self.app = app

    def counts_active_time(self):
        return self.active_time

    def on_enter(self):
        pass

    def on_exit(self):
        pass

    def on_resume(self):
        """The scene above this one was popped."""

    def handle_event(self, ev):
        pass

    def update(self, dt):
        pass

    def draw(self, surf):
        pass
