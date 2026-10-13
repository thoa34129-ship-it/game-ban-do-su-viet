"""GameSession and the non-blocking BootFlow (§B8 boot steps 1-7, H1 4b/4c, M8 last_owner lifecycle).

The Boot scene (FEAT-005) calls BootFlow.update() once per frame and draws `progress` / `status`; when
`needs_merge_prompt` is true it shows the merge dialog and calls accept_merge() or skip_merge(). When `done`
is true, `session` holds the GameSession.
"""

import re
import time

from content import loader
from core.analytics import AnalyticsBatcher
from core.config import BOOT_TIMEOUT_S, IS_WEB
from core.save import GUEST, SaveManager, doc_has_progress

MODE_ACCOUNT = "account"
MODE_GUEST = "guest"
MODE_OFFLINE = "offline"
LAST_OWNER = "last_owner"
_OWNER_RE = re.compile(r"^u[0-9]+$")


def decide_mode(result):
    """Strict mode rule: Account/Guest only for a 200 whose JSON is an object with key 'user'."""
    if result is None or not result.ok or result.status != 200 or not isinstance(result.data, dict):
        return MODE_OFFLINE, None
    if "user" not in result.data:
        return MODE_OFFLINE, None
    user = result.data["user"]
    if user is None:
        return MODE_GUEST, None
    if isinstance(user, dict) and isinstance(user.get("id"), int):
        return MODE_ACCOUNT, user
    return MODE_OFFLINE, None


def badge_text(mode, display_name=None):
    if mode == MODE_ACCOUNT:
        return "Trực tuyến · " + (display_name or "")
    if mode == MODE_GUEST:
        return "Khách"
    return "Ngoại tuyến · " + display_name if display_name else "Ngoại tuyến"


class GameSession:
    def __init__(self, mode, user, content, save, api, storage, analytics=None, map_geo=None, toasts=None):
        self.mode = mode
        self.user = user
        self.content = content
        self.save = save
        self.api = api
        self.storage = storage
        self.analytics = analytics or AnalyticsBatcher(api, save, enabled=False)
        self.map_geo = map_geo
        self.toasts = toasts if toasts is not None else []

    def toast(self, text):
        if not self.toasts or self.toasts[-1] != text:
            self.toasts.append(text)

    @property
    def online(self):
        return self.mode != MODE_OFFLINE

    @property
    def badge(self):
        name = self.user.get("display_name") if self.user else self.save.display_name
        return badge_text(self.mode, name if self.mode != MODE_GUEST else None)

    def update(self, dt):
        """Once per frame: drain network results, sync, analytics."""
        self.api.pump()
        self.save.pump()
        self.analytics.update(dt)

    def clear_last_owner(self):
        """In-game 'Đăng xuất' (before navigating to /logout) - M8 removal (1)."""
        self.storage.remove(LAST_OWNER)


class BootFlow:
    S_START, S_WAIT, S_PUSH, S_PULL, S_OFFER, S_IMPORT, S_DONE = "start", "wait", "push", "pull", "offer", "import", "done"
    _PROGRESS = {"start": 0.05, "wait": 0.3, "push": 0.55, "pull": 0.7, "offer": 0.85, "import": 0.9, "done": 1.0}

    def __init__(self, api, storage, bundled_content=None, is_web=IS_WEB, clock=time.monotonic,
                 timeout_s=BOOT_TIMEOUT_S, map_geo=None, now_ms=None, new_id=None):
        self.api = api
        self.storage = storage
        self.bundled = bundled_content
        self.is_web = is_web
        self.clock = clock
        self.timeout_s = timeout_s
        self.map_geo = map_geo
        self.now_ms = now_ms
        self.new_id = new_id
        self.toasts = []
        self.state = self.S_START
        self.mode = None
        self.user = None
        self.content = None
        self.save = None
        self.guest = None
        self.session = None
        self.last_owner = ""
        self._t0 = None
        self._me = self._bundle = self._req = None

    # ---------------------------------------------------------------- public

    @property
    def done(self):
        return self.state == self.S_DONE

    @property
    def progress(self):
        return self._PROGRESS[self.state]

    @property
    def status(self):
        return {
            "start": "Đang tải dữ liệu…",
            "wait": "Đang kết nối máy chủ…",
            "push": "Đang đồng bộ tiến độ…",
            "pull": "Đang tải tiến độ…",
            "offer": "Phát hiện tiến độ chơi khách",
            "import": "Đang gộp tiến độ…",
            "done": "Sẵn sàng",
        }[self.state]

    @property
    def needs_merge_prompt(self):
        return self.state == self.S_OFFER

    def toast(self, text):
        if not self.toasts or self.toasts[-1] != text:
            self.toasts.append(text)

    def accept_merge(self):
        if self.state != self.S_OFFER:
            return
        self._req = self.api.import_guest(self.guest.import_payload())
        self.state = self.S_IMPORT

    def skip_merge(self):
        if self.state == self.S_OFFER:
            self._finish()  # the guest save stays untouched; the offer reappears at the next boot

    def update(self, dt=0.0):
        self.api.pump()
        if self.save is not None:
            self.save.pump()
        handler = getattr(self, "_step_" + self.state, None)
        if handler is not None:
            handler()

    # ---------------------------------------------------------------- steps

    def _step_start(self):
        # step 1: bundled content (always, as fallback) and last_owner
        if self.bundled is None:
            self.bundled = loader.load_bundled()
        if self.is_web:
            self.last_owner = self.storage.get(LAST_OWNER) or ""
        # step 2: me + bundle in parallel
        self._me = self.api.me()
        self._bundle = self.api.content_bundle()
        self._t0 = self.clock()
        self.state = self.S_WAIT

    def _step_wait(self):
        timed_out = self.clock() - self._t0 >= self.timeout_s
        if not (self._me.done and self._bundle.done) and not timed_out:
            return
        # step 3: mode + content
        self.mode, self.user = decide_mode(self._me.result if self._me.done else None)
        self.content = self.bundled
        if self.mode != MODE_OFFLINE:
            res = self._bundle.result if self._bundle.done else None
            if res is not None and res.ok and res.status == 200 and loader.check_bundle(res.data):
                self.content = loader.load_bundle(res.data)
            else:
                print("[content] fallback to bundled")
        if self.mode == MODE_ACCOUNT:
            self._boot_account()
        elif self.mode == MODE_GUEST:
            self._boot_guest()
        else:
            self._boot_offline()

    def _make_save(self, owner, display_name=None):
        return SaveManager(self.storage, self.content, owner=owner, display_name=display_name, api=self.api,
                           toast=self.toast, now_ms=self.now_ms, new_id=self.new_id).load()

    def _boot_account(self):
        owner = "u%d" % self.user["id"]
        self.storage.set(LAST_OWNER, owner)                      # 4a
        self.save = self._make_save(owner, self.user.get("display_name"))
        self.save.sync_enabled = True
        self.save.sync()                                          # 4b: dirty chapters, then the review
        self.state = self.S_PUSH

    def _step_push(self):
        if not self.save.sync_idle:
            return
        self._req = self.api.get_progress()                       # 4c
        self.state = self.S_PULL

    def _step_pull(self):
        if not self._req.done:
            return
        res = self._req.result
        if res.ok and res.status == 200 and isinstance(res.data, dict):
            self.save.apply_server_progress(res.data)
        else:
            self.save.sync_failed = True                         # "Chưa đồng bộ"; local copy kept
        self.guest = self._make_save(GUEST)                       # 4d
        if doc_has_progress(self.guest.data):
            self.state = self.S_OFFER
        else:
            self._finish()

    def _step_import(self):
        if not self._req.done:
            return
        res = self._req.result
        if res.ok and res.status == 200 and isinstance(res.data, dict):
            self.save.apply_import_response(res.data, self.guest)
        else:
            self.toast("Không gộp được tiến độ khách, thử lại lần sau")
        self._finish()

    def _boot_guest(self):
        self.storage.remove(LAST_OWNER)                           # step 5 (M8 removal 3)
        self.save = self._make_save(GUEST)
        self._finish()

    def _boot_offline(self):
        owner = self.last_owner if self.is_web and _OWNER_RE.match(self.last_owner or "") else GUEST
        self.save = self._make_save(owner)                        # step 6: changes under u<id> are marked dirty
        self._finish()

    def _finish(self):
        self.save.init_runs()
        analytics = AnalyticsBatcher(self.api, self.save, enabled=self.is_web, online=self.mode != MODE_OFFLINE,
                                     now_ms=self.now_ms)
        analytics.track("session_start", None, {"mode": self.mode})
        if self.mode == MODE_OFFLINE:
            analytics.track("offline_mode", None, {})
        self.session = GameSession(self.mode, self.user, self.content, self.save, self.api, self.storage,
                                   analytics, self.map_geo, self.toasts)
        self.save.toast = self.session.toast
        self.state = self.S_DONE
