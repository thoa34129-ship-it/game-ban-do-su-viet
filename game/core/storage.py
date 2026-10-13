"""Key/value storage of strings (§B4.2, §B8).

Python always uses unprefixed keys ("save:v1:guest", "save:v1:u<id>", "settings", "last_owner").
WebStorage goes through the bridge (which adds "bando:"); FileStorage writes ~/.bando_vn/ atomically.
A failure is reported once through the `on_error` callback (a toast in the game).
"""

import re

from core.config import IS_WEB

ERROR_TOAST = "Không lưu được dữ liệu trên thiết bị này"


class _Base:
    def __init__(self, on_error=None):
        self.on_error = on_error
        self._warned = False

    def _fail(self, what, exc):
        print("[storage] %s failed: %s" % (what, exc))
        if not self._warned:
            self._warned = True
            if self.on_error is not None:
                self.on_error(ERROR_TOAST)


class WebStorage(_Base):
    """localStorage through window.BandoBridge (values are ASCII JSON)."""

    def get(self, key):
        from net import js

        try:
            return js.read_result(js.call("storageGet", key)) or ""
        except Exception as exc:
            self._fail("get " + key, exc)
            return ""

    def set(self, key, value):
        from net import js

        try:
            ok = js.call("storageSet", key, js.send_payload(value)) == "1"
        except Exception as exc:
            self._fail("set " + key, exc)
            return False
        if not ok:
            self._fail("set " + key, "storageSet returned 0")
        return ok

    def remove(self, key):
        from net import js

        try:
            return js.call("storageRemove", key) == "1"
        except Exception as exc:
            self._fail("remove " + key, exc)
            return False


def file_name(key):
    """'save:v1:guest' -> save_v1.json; '<key>:corrupt-<n>' -> <base>.corrupt-<n>.json; others sanitized."""
    suffix = ""
    if ":corrupt-" in key:
        key, _, stamp = key.partition(":corrupt-")
        suffix = ".corrupt-" + re.sub(r"[^0-9]", "", stamp)
    name = "save_v1" if key == "save:v1:guest" else re.sub(r"[^A-Za-z0-9_.-]", "_", key)
    return name + suffix + ".json"


class FileStorage(_Base):
    """Desktop storage: one file per key under ~/.bando_vn/, written tmp -> os.replace."""

    def __init__(self, root=None, on_error=None):
        super().__init__(on_error)
        from pathlib import Path

        self.root = Path(root) if root is not None else Path.home() / ".bando_vn"

    def _path(self, key):
        return self.root / file_name(key)

    def get(self, key):
        p = self._path(key)
        try:
            return p.read_text(encoding="utf-8") if p.is_file() else ""
        except OSError as exc:
            self._fail("get " + key, exc)
            return ""

    def set(self, key, value):
        import os

        p = self._path(key)
        tmp = p.with_name(p.name + ".tmp")
        try:
            self.root.mkdir(parents=True, exist_ok=True)
            tmp.write_text(value, encoding="utf-8")
            os.replace(tmp, p)
            return True
        except OSError as exc:
            self._fail("set " + key, exc)
            return False

    def remove(self, key):
        p = self._path(key)
        try:
            if p.is_file():
                p.unlink()
            return True
        except OSError as exc:
            self._fail("remove " + key, exc)
            return False


def create_storage(on_error=None):
    return WebStorage(on_error) if IS_WEB else FileStorage(on_error=on_error)
