/* Bản đồ Sử Việt – shared helpers for the HTML pages (loaded by base.html on every page).
 *
 * window.BandoApi:
 *   request(method, url, body?)  -> Promise<data|null>  (JSON, credentials same-origin,
 *                                   X-CSRF-Token from the bando_csrf cookie, read per request)
 *   get(url) / post(url, body) / put(url, body) / patch(url, body) / del(url)
 *   ApiError                     -> Error with .status, .code, .message, .details (error envelope §B6.0)
 *   logout()                     -> removes localStorage "bando:last_owner", POST /api/auth/logout, location = "/"
 *   el(tag, attrs?, children?)   -> element built with createElement/textContent/setAttribute only
 *   clear(node)                  -> removes every child node
 *   showStatus(node, message, kind?) / hideStatus(node)  (kind: "error" | "success" | "info")
 * Dynamic text is never inserted as HTML (§B12 output escaping).
 */
(function () {
  "use strict";

  const CSRF_COOKIE = "bando_csrf";
  const LAST_OWNER_KEY = "bando:last_owner";

  class ApiError extends Error {
    constructor(status, code, message, details) {
      super(message);
      this.name = "ApiError";
      this.status = status;
      this.code = code;
      this.details = details === undefined ? null : details;
    }
  }

  function readCookie(name) {
    const parts = document.cookie ? document.cookie.split(";") : [];
    for (const part of parts) {
      const idx = part.indexOf("=");
      if (idx < 0) continue;
      if (part.slice(0, idx).trim() === name) {
        return decodeURIComponent(part.slice(idx + 1).trim());
      }
    }
    return null;
  }

  async function request(method, url, body) {
    const upper = method.toUpperCase();
    const headers = { Accept: "application/json" };
    const init = { method: upper, credentials: "same-origin", headers: headers };
    if (body !== undefined) {
      headers["Content-Type"] = "application/json";
      init.body = typeof body === "string" ? body : JSON.stringify(body);
    }
    if (upper !== "GET" && upper !== "HEAD") {
      const token = readCookie(CSRF_COOKIE);
      if (token) headers["X-CSRF-Token"] = token;
    }
    let resp;
    try {
      resp = await fetch(url, init);
    } catch (e) {
      throw new ApiError(0, "network", "Không kết nối được máy chủ. Vui lòng thử lại.", null);
    }
    const text = resp.status === 204 ? "" : await resp.text();
    let data = null;
    if (text) {
      try {
        data = JSON.parse(text);
      } catch (e) {
        data = null;
      }
    }
    if (!resp.ok) {
      const err = data && typeof data === "object" && data.error ? data.error : {};
      throw new ApiError(
        resp.status,
        err.code || "http_" + resp.status,
        err.message || "Có lỗi xảy ra (mã " + resp.status + "). Vui lòng thử lại.",
        err.details === undefined ? null : err.details
      );
    }
    return data;
  }

  async function logout() {
    try {
      localStorage.removeItem(LAST_OWNER_KEY);
    } catch (e) {
      /* storage unavailable: nothing to clear */
    }
    try {
      await request("POST", "/api/auth/logout");
    } finally {
      window.location.assign("/");
    }
  }

  function el(tag, attrs, children) {
    const node = document.createElement(tag);
    if (attrs) {
      for (const [key, value] of Object.entries(attrs)) {
        if (value === null || value === undefined || value === false) continue;
        if (key === "text") node.textContent = String(value);
        else if (key === "className") node.className = String(value);
        else if (value === true) node.setAttribute(key, "");
        else node.setAttribute(key, String(value));
      }
    }
    if (children !== undefined && children !== null) {
      const list = Array.isArray(children) ? children : [children];
      for (const child of list) {
        if (child === null || child === undefined) continue;
        node.appendChild(typeof child === "object" ? child : document.createTextNode(String(child)));
      }
    }
    return node;
  }

  function clear(node) {
    while (node && node.firstChild) node.removeChild(node.firstChild);
  }

  function showStatus(node, message, kind) {
    if (!node) return;
    node.textContent = message;
    node.classList.remove("alert-error", "alert-success", "alert-info");
    node.classList.add("alert-" + (kind || "info"));
    node.hidden = false;
  }

  function hideStatus(node) {
    if (!node) return;
    node.textContent = "";
    node.hidden = true;
  }

  function wireLogout() {
    for (const button of document.querySelectorAll('[data-action="logout"]')) {
      button.addEventListener("click", function () {
        button.disabled = true;
        logout().catch(function () {
          /* navigation already happens in logout() */
        });
      });
    }
    const page = document.querySelector("[data-auto-logout]");
    if (page) {
      logout().catch(function () {
        const status = document.getElementById("logout-status");
        if (status) status.textContent = "Không đăng xuất được. Vui lòng thử lại.";
      });
    }
  }

  window.BandoApi = {
    ApiError: ApiError,
    request: request,
    get: function (url) { return request("GET", url); },
    post: function (url, body) { return request("POST", url, body); },
    put: function (url, body) { return request("PUT", url, body); },
    patch: function (url, body) { return request("PATCH", url, body); },
    del: function (url) { return request("DELETE", url); },
    logout: logout,
    el: el,
    clear: clear,
    showStatus: showStatus,
    hideStatus: hideStatus,
    readCookie: readCookie,
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", wireLogout);
  } else {
    wireLogout();
  }
})();
