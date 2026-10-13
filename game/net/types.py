"""ApiResult (§B4.2). error is one of network, timeout, bad_request, bad_json, bridge_error, offline, http_<status>."""

from dataclasses import dataclass


@dataclass
class ApiResult:
    ok: bool
    status: int
    data: object
    error: object  # str | None

    @property
    def error_code(self):
        """The API envelope code ({"error": {"code": ...}}) if present, else None."""
        if isinstance(self.data, dict) and isinstance(self.data.get("error"), dict):
            code = self.data["error"].get("code")
            return code if isinstance(code, str) else None
        return None

    @property
    def error_message(self):
        if isinstance(self.data, dict) and isinstance(self.data.get("error"), dict):
            msg = self.data["error"].get("message")
            return msg if isinstance(msg, str) else None
        return None
