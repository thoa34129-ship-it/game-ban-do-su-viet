/* Admin users: search/filter/paginate (GET /api/admin/users), toggle active and change role
 * (PATCH /api/admin/users/{id}) with Vietnamese confirm() dialogs. Requires api.js. */
(function () {
  "use strict";
  const api = window.BandoApi;
  const form = document.getElementById("user-filter");
  const rows = document.getElementById("user-rows");
  const status = document.getElementById("users-status");
  const prev = document.getElementById("page-prev");
  const next = document.getElementById("page-next");
  const info = document.getElementById("page-info");
  if (!form || !rows) return;

  const PAGE_SIZE = 20;
  const state = { page: 1, total: 0 };
  const ROLE_LABELS = { player: "Người chơi", admin: "Quản trị viên" };

  function formatTime(iso) {
    if (!iso) return "Chưa đăng nhập";
    const d = new Date(iso);
    return isNaN(d.getTime()) ? iso : d.toLocaleString("vi-VN");
  }

  function query() {
    const params = new URLSearchParams();
    const q = form.elements.q.value.trim();
    if (q) params.set("q", q.slice(0, 100));
    if (form.elements.role.value) params.set("role", form.elements.role.value);
    if (form.elements.is_active.value) params.set("is_active", form.elements.is_active.value);
    params.set("page", String(state.page));
    params.set("page_size", String(PAGE_SIZE));
    return params.toString();
  }

  async function patchUser(user, body, question) {
    if (!window.confirm(question)) return;
    try {
      await api.patch("/api/admin/users/" + encodeURIComponent(user.id), body);
      api.showStatus(status, "Đã cập nhật người dùng " + user.username + ".", "success");
      await load(false);
    } catch (err) {
      api.showStatus(status, err.message, "error");
    }
  }

  function actions(user) {
    const toggle = api.el("button", {
      type: "button",
      className: "button button-small",
      text: user.is_active ? "Khóa tài khoản" : "Mở khóa",
    });
    toggle.addEventListener("click", function () {
      const question = user.is_active
        ? "Khóa tài khoản " + user.username + "? Người dùng này sẽ bị đăng xuất và không thể đăng nhập."
        : "Mở khóa tài khoản " + user.username + "?";
      patchUser(user, { is_active: !user.is_active }, question);
    });
    const newRole = user.role === "admin" ? "player" : "admin";
    const role = api.el("button", {
      type: "button",
      className: "button button-small",
      text: newRole === "admin" ? "Cấp quyền quản trị" : "Chuyển thành người chơi",
    });
    role.addEventListener("click", function () {
      patchUser(
        user,
        { role: newRole },
        "Đổi vai trò của " + user.username + " thành “" + ROLE_LABELS[newRole] + "”?"
      );
    });
    return api.el("td", { className: "actions" }, [toggle, role]);
  }

  function render(data) {
    api.clear(rows);
    state.total = data.total;
    if (!data.items.length) {
      rows.appendChild(api.el("tr", null, api.el("td", { colspan: 8, text: "Không tìm thấy người dùng nào." })));
    }
    for (const user of data.items) {
      rows.appendChild(
        api.el("tr", null, [
          api.el("td", { text: user.id }),
          api.el("td", { text: user.email }),
          api.el("td", { text: user.username }),
          api.el("td", { text: user.display_name }),
          api.el("td", { text: ROLE_LABELS[user.role] || user.role }),
          api.el("td", { text: user.is_active ? "Đang hoạt động" : "Bị khóa" }),
          api.el("td", { text: formatTime(user.last_login_at) }),
          actions(user),
        ])
      );
    }
    const pages = Math.max(1, Math.ceil(data.total / PAGE_SIZE));
    info.textContent = "Trang " + data.page + "/" + pages + " · " + data.total + " người dùng";
    prev.disabled = data.page <= 1;
    next.disabled = data.page >= pages;
  }

  async function load(clearStatus) {
    try {
      render(await api.get("/api/admin/users?" + query()));
      if (clearStatus !== false) api.hideStatus(status);
    } catch (err) {
      api.showStatus(status, err.message, "error");
    }
  }

  form.addEventListener("submit", function (ev) {
    ev.preventDefault();
    state.page = 1;
    load();
  });
  prev.addEventListener("click", function () {
    if (state.page > 1) {
      state.page -= 1;
      load();
    }
  });
  next.addEventListener("click", function () {
    state.page += 1;
    load();
  });
  load();
})();
