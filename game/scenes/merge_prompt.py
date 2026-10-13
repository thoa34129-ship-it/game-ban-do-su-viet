"""Guest merge prompt (§B8 boot step 4d). Gộp -> BootFlow.accept_merge(); Bỏ qua -> skip_merge() (the guest
save stays and the offer reappears at the next boot)."""

from core.scene import Scene
from ui.widgets import Modal

PROMPT = "Phát hiện tiến độ chơi khách trên trình duyệt này. Gộp vào tài khoản?"


class MergePromptScene(Scene):
    overlay = True

    def __init__(self, app, flow):
        super().__init__(app)
        self.flow = flow
        self.modal = Modal("Tiến độ chơi khách", PROMPT, [("Gộp", self._merge), ("Bỏ qua", self._skip)], cancel=1)

    def _merge(self):
        self.app.play("click")
        self.flow.accept_merge()
        self.app.scenes.pop()

    def _skip(self):
        self.app.play("click")
        self.flow.skip_merge()
        self.app.scenes.pop()

    def handle_event(self, ev):
        self.modal.handle(ev)

    def draw(self, surf):
        self.modal.draw(surf)
