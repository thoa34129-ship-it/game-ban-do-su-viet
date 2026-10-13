"""Boot scene (§B8 boot sequence, §B11.7): one non-blocking step per frame, then core.session.BootFlow is
driven once per frame until it is done. Shows a progress bar and the Vietnamese status line; opens the merge
prompt when BootFlow asks for it."""

from content import loader
from core import assets, config
from core.audio import SoundManager
from core.scene import Scene
from core.session import BootFlow
from scenes import draw_background
from ui import text, theme
from ui.widgets import ProgressBar, draw_icon

STEPS = (
    ("fonts", "Đang tải phông chữ…"),
    ("sound", "Đang tải âm thanh…"),
    ("content", "Đang tải nội dung…"),
    ("map", "Đang vẽ bản đồ…"),
    ("account", "Đang kết nối máy chủ…"),
)
PRE_SHARE = 0.4  # share of the bar used by the local steps


class BootScene(Scene):
    def __init__(self, app):
        super().__init__(app)
        self.step = 0
        self.flow = None
        self.content = None
        self.prompted = False
        self.error = None
        self.bar = ProgressBar((340, 400, 600, 18))

    @property
    def progress(self):
        if self.step < len(STEPS) - 1:
            return PRE_SHARE * self.step / (len(STEPS) - 1)
        return PRE_SHARE + (1 - PRE_SHARE) * (self.flow.progress if self.flow else 0.0)

    @property
    def status(self):
        if self.error:
            return self.error
        if self.flow is not None:
            return self.flow.status
        return STEPS[self.step][1]

    def update(self, dt):
        if self.error:
            return
        name = STEPS[self.step][0]
        try:
            if name == "fonts":
                for size in (theme.FONT_SMALL, theme.FONT_BODY, theme.FONT_HEADING, theme.FONT_TITLE):
                    assets.font(size)
                    assets.font(size, "bold")
                self.step += 1
            elif name == "sound":
                self.app.sound = SoundManager()
                self.app.apply_settings()
                self.step += 1
            elif name == "content":
                self.content = loader.load_bundled(config.BUNDLE_PATH)
                self.app.map_geo = loader.load_map(config.MAP_PATH)
                self.step += 1
            elif name == "map":
                self.app.world()
                self.step += 1
            else:
                self._account(dt)
        except Exception as exc:  # broken bundled data: show the reason instead of crashing the loop
            print("[boot] failed:", repr(exc))
            self.error = "Không tải được dữ liệu trò chơi. Hãy tải lại trang."

    def _account(self, dt):
        if self.flow is None:
            if self.app.api is None:
                from net import create_client
                from net.api import GameApi

                self.app.api = GameApi(create_client())
            self.flow = BootFlow(self.app.api, self.app.storage, self.content, is_web=self.app.is_web,
                                 map_geo=self.app.map_geo)
            self.app.flow = self.flow
        self.flow.update(dt)
        if self.flow.needs_merge_prompt and not self.prompted:
            from scenes.merge_prompt import MergePromptScene

            self.prompted = True
            self.app.scenes.push(MergePromptScene(self.app, self.flow))
        if self.flow.done:
            self.app.session = self.flow.session
            self.app.flow = None
            self.app.session.analytics.flush()  # session_start reaches the server right after boot
            self.app.go_menu()

    def draw(self, surf):
        draw_background(surf)
        text.draw(surf, config.TITLE, (640, 220), theme.FONT_HUGE, theme.ACCENT, "bold", anchor="center")
        text.draw(surf, config.SUBTITLE, (640, 290), theme.FONT_BODY, theme.TEXT_MUTED, anchor="center")
        self.bar.draw(surf, self.progress)
        color = theme.DANGER_TEXT if self.error else theme.TEXT
        text.draw(surf, self.status, (640, 450), theme.FONT_BODY, color, anchor="center")
        labels = ("Phông chữ", "Âm thanh", "Nội dung", "Bản đồ", "Tài khoản")
        x = 640 - (len(labels) - 1) * 70
        for i, label in enumerate(labels):
            done = i < self.step or (self.flow is not None and self.flow.done)
            col = theme.SUCCESS_TEXT if done else theme.TEXT_MUTED
            rect = text.draw(surf, label, (x + i * 140 + 12, 500), theme.FONT_SMALL, col, anchor="center")
            draw_icon(surf, "check" if done else "info", (rect.left - 14, rect.centery), 16, col, 2)
