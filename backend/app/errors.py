"""Error envelope and exception handlers (§B6.0, §B13).

`/api` paths always get `{"error": {"code", "message", "details"}}`; other paths get the HTML error pages
(errors/403.html, errors/404.html, errors/500.html) rendered through templating.render (CSP).
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError
from starlette.exceptions import HTTPException as StarletteHTTPException

log = logging.getLogger("app.errors")

_HTTP_CODES = {
    400: ("bad_request", "Yêu cầu không hợp lệ."),
    401: ("not_authenticated", "Bạn cần đăng nhập."),
    403: ("forbidden", "Bạn không có quyền truy cập."),
    404: ("not_found", "Không tìm thấy."),
    405: ("method_not_allowed", "Phương thức không được hỗ trợ."),
    413: ("payload_too_large", "Dữ liệu gửi lên quá lớn."),
    415: ("unsupported_media_type", "Kiểu dữ liệu không được hỗ trợ."),
    429: ("rate_limited", "Bạn thao tác quá nhanh, vui lòng thử lại sau."),
}

# Field-specific messages for the auth forms (§B7).
_FIELD_MESSAGES = {
    "email": "Email không hợp lệ",
    "password": "Mật khẩu cần 8–128 ký tự, gồm chữ và số",
    "username": "Tên đăng nhập cần 3–32 ký tự, chỉ gồm chữ không dấu, số, dấu _ hoặc dấu .",
    "display_name": "Tên hiển thị cần 1–50 ký tự và không chứa ký tự điều khiển",
}

_TYPE_MESSAGES = {
    "missing": "Thiếu trường bắt buộc",
    "extra_forbidden": "Trường không được phép",
    "string_too_short": "Chuỗi quá ngắn (tối thiểu {min_length} ký tự)",
    "string_too_long": "Chuỗi quá dài (tối đa {max_length} ký tự)",
    "string_pattern_mismatch": "Định dạng không hợp lệ",
    "string_type": "Phải là chuỗi",
    "int_type": "Phải là số nguyên",
    "int_parsing": "Phải là số nguyên",
    "bool_type": "Phải là true/false",
    "bool_parsing": "Phải là true/false",
    "list_type": "Phải là danh sách",
    "dict_type": "Phải là object",
    "model_type": "Phải là object",
    "too_short": "Danh sách quá ngắn (tối thiểu {min_length} phần tử)",
    "too_long": "Danh sách quá dài (tối đa {max_length} phần tử)",
    "greater_than_equal": "Giá trị phải ≥ {ge}",
    "less_than_equal": "Giá trị phải ≤ {le}",
    "literal_error": "Giá trị không được chấp nhận",
    "enum": "Giá trị không được chấp nhận",
    "json_invalid": "JSON không hợp lệ",
    "uuid_parsing": "UUID không hợp lệ",
}


class AppError(Exception):
    def __init__(
        self,
        status: int,
        code: str,
        message: str,
        details=None,
        headers: dict | None = None,
    ) -> None:
        super().__init__(code)
        self.status = status
        self.code = code
        self.message = message
        self.details = details
        self.headers = headers


def error_body(code: str, message: str, details=None) -> dict:
    return {"error": {"code": code, "message": message, "details": details}}


def error_response(status: int, code: str, message: str, details=None, headers=None) -> JSONResponse:
    return JSONResponse(error_body(code, message, details), status_code=status, headers=headers)


def _is_api(request: Request) -> bool:
    return request.url.path.startswith("/api")


def _html_error(request: Request, status: int):
    from app.templating import render

    name = {403: "errors/403.html", 404: "errors/404.html"}.get(status, "errors/500.html")
    return render(request, name, {"status": status}, status=status)


def _translate(err: dict) -> str:
    loc = err.get("loc") or ()
    etype = err.get("type", "")
    field = next((p for p in reversed(loc) if isinstance(p, str)), None)
    if field in _FIELD_MESSAGES and len(loc) == 2 and loc[0] == "body":
        return _FIELD_MESSAGES[field]
    if etype == "value_error":
        ctx_err = (err.get("ctx") or {}).get("error")
        if ctx_err is not None:
            return str(ctx_err)
    template = _TYPE_MESSAGES.get(etype)
    if template:
        try:
            return template.format(**(err.get("ctx") or {}))
        except (KeyError, IndexError, ValueError):
            return template
    return str(err.get("msg", "Không hợp lệ"))


def validation_details(errors) -> list[dict]:
    return [
        {"loc": [p if isinstance(p, (int, str)) else str(p) for p in (e.get("loc") or ())], "msg": _translate(e)}
        for e in errors
    ]


def install_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(request: Request, exc: AppError):
        if not _is_api(request) and exc.status in (403, 404):
            return _html_error(request, exc.status)
        return error_response(exc.status, exc.code, exc.message, exc.details, exc.headers)

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(request: Request, exc: StarletteHTTPException):
        code, message = _HTTP_CODES.get(exc.status_code, ("http_error", "Có lỗi xảy ra."))
        if exc.status_code == 413:
            code, message = _HTTP_CODES[413]
        headers = getattr(exc, "headers", None)
        if not _is_api(request) and exc.status_code in (403, 404):
            return _html_error(request, exc.status_code)
        return error_response(exc.status_code, code, message, None, headers)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(request: Request, exc: RequestValidationError):
        return error_response(422, "validation_error", "Dữ liệu không hợp lệ.", validation_details(exc.errors()))

    @app.exception_handler(OperationalError)
    async def _db_error(request: Request, exc: OperationalError):
        log.error("database unavailable: %s", exc)
        return error_response(503, "db_unavailable", "Máy chủ đang bận, vui lòng thử lại.")

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception):
        log.error("unhandled error on %s %s", request.method, request.url.path, exc_info=exc)
        if not _is_api(request):
            try:
                return _html_error(request, 500)
            except Exception:  # template failure must not hide the original error
                pass
        return error_response(500, "internal_error", "Lỗi máy chủ, vui lòng thử lại sau.")
