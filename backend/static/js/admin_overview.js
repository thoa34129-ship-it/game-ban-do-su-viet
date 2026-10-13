/* Admin overview: GET /api/admin/analytics/summary?days=N rendered as stats, tables and CSS bar charts.
 * Bar widths are set through element.style in JS (allowed by the CSP; templates carry no style= attribute).
 * Requires api.js. */
(function () {
  "use strict";
  const api = window.BandoApi;
  const form = document.getElementById("period-form");
  const select = document.getElementById("period-days");
  const status = document.getElementById("overview-status");
  if (!form || !select) return;

  const EVENT_LABELS = {
    session_start: "Bắt đầu phiên",
    chapter_start: "Bắt đầu chương",
    location_complete: "Hoàn thành địa danh",
    question_answer: "Trả lời câu hỏi",
    hint_used: "Dùng gợi ý",
    timeline_submit: "Nộp dòng thời gian",
    chapter_complete: "Hoàn thành chương",
    review_session: "Phiên ôn tập",
    offline_mode: "Chế độ ngoại tuyến",
  };

  function setText(id, value) {
    const node = document.getElementById(id);
    if (node) node.textContent = String(value);
  }

  function barChart(listId, entries, emptyText) {
    const list = document.getElementById(listId);
    if (!list) return;
    api.clear(list);
    if (!entries.length) {
      list.appendChild(api.el("li", { className: "muted", text: emptyText }));
      return;
    }
    const max = Math.max(1, ...entries.map(function (e) { return e.value; }));
    for (const entry of entries) {
      const bar = api.el("span", { className: "bar", "aria-hidden": "true" });
      bar.style.width = Math.round((entry.value / max) * 100) + "%";
      list.appendChild(
        api.el("li", { className: "bar-row" }, [
          api.el("span", { className: "bar-label", text: entry.label }),
          api.el("span", { className: "bar-track" }, bar),
          api.el("span", { className: "bar-value", text: entry.value }),
        ])
      );
    }
  }

  function fixed(n) {
    return Number(n).toLocaleString("vi-VN", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  }

  function render(data) {
    setText("users-total", data.users.total);
    setText("users-active", data.users.active);
    setText("users-disabled", data.users.disabled);
    setText("users-admins", data.users.admins);
    setText("users-new", data.users.new_in_period);
    setText("players-active", data.active_players_in_period);

    barChart(
      "daily-sessions",
      data.daily_sessions.map(function (d) { return { label: d.date, value: d.sessions }; }),
      "Chưa có phiên chơi nào."
    );
    barChart(
      "events-by-name",
      Object.entries(data.events_by_name)
        .sort(function (a, b) { return b[1] - a[1] || a[0].localeCompare(b[0]); })
        .map(function (e) { return { label: EVENT_LABELS[e[0]] || e[0], value: e[1] }; }),
      "Chưa có sự kiện phân tích nào trong kỳ."
    );

    const chapterBody = document.getElementById("chapter-stats");
    api.clear(chapterBody);
    for (const ch of data.chapters) {
      chapterBody.appendChild(
        api.el("tr", null, [
          api.el("th", { scope: "row", text: ch.title }),
          api.el("td", { text: ch.players_started }),
          api.el("td", { text: ch.players_completed }),
          api.el("td", { text: fixed(ch.avg_best_score) }),
          api.el("td", { text: fixed(ch.avg_stars) }),
        ])
      );
    }

    const missedBody = document.getElementById("missed-questions");
    api.clear(missedBody);
    if (!data.most_missed_questions.length) {
      missedBody.appendChild(api.el("tr", null, api.el("td", { colspan: 4, text: "Chưa có dữ liệu ôn tập." })));
    }
    for (const q of data.most_missed_questions) {
      missedBody.appendChild(
        api.el("tr", null, [
          api.el("td", null, api.el("code", { text: q.question_id })),
          api.el("td", { text: q.prompt }),
          api.el("td", { text: q.total_wrong }),
          api.el("td", { text: q.players }),
        ])
      );
    }
  }

  async function load() {
    api.showStatus(status, "Đang tải số liệu…", "info");
    try {
      const days = encodeURIComponent(select.value);
      render(await api.get("/api/admin/analytics/summary?days=" + days));
      api.hideStatus(status);
    } catch (err) {
      api.showStatus(status, err.message, "error");
    }
  }

  form.addEventListener("submit", function (ev) {
    ev.preventDefault();
    load();
  });
  load();
})();
