/* Player dashboard: per-chapter progress, totals, review queue size and rank (GET /api/progress,
 * /api/content/chapters, /api/leaderboard). Requires api.js. */
(function () {
  "use strict";
  const api = window.BandoApi;
  const status = document.getElementById("dashboard-status");
  const rows = document.getElementById("chapter-rows");
  if (!rows) return;

  function setText(id, value) {
    const node = document.getElementById(id);
    if (node) node.textContent = String(value);
  }

  function starsLabel(n) {
    return "★".repeat(n) + "☆".repeat(Math.max(0, 3 - n)) + " (" + n + "/3)";
  }

  function render(chapters, progress, board) {
    const totals = progress.totals || { score: 0, stars: 0, chapters_completed: 0 };
    setText("total-score", totals.score);
    setText("total-stars", totals.stars);
    setText("chapters-completed", totals.chapters_completed + "/" + chapters.length);
    setText("review-count", (progress.review && progress.review.items ? progress.review.items.length : 0));
    setText("my-rank", board && board.me ? "#" + board.me.rank : "Chưa xếp hạng");

    api.clear(rows);
    for (const ch of chapters) {
      const rec = (progress.chapters || {})[ch.id];
      let state = "Chưa bắt đầu";
      if (rec && rec.completed) state = "Đã hoàn thành";
      else if (rec && rec.completed_locations.length) state = "Đang chơi";
      const locs = rec ? rec.completed_locations.length : 0;
      const frags = rec ? rec.fragments.length : 0;
      rows.appendChild(
        api.el("tr", null, [
          api.el("th", { scope: "row", text: "Chương " + ch.order + ": " + ch.title }),
          api.el("td", { text: state }),
          api.el("td", { text: locs + "/" + ch.location_count }),
          api.el("td", { text: frags + "/" + ch.location_count }),
          api.el("td", { text: (rec ? rec.best_score : 0) + "/" + ch.max_score }),
          api.el("td", { text: starsLabel(rec ? rec.stars : 0) }),
        ])
      );
    }
  }

  async function load() {
    try {
      const results = await Promise.all([
        api.get("/api/content/chapters"),
        api.get("/api/progress"),
        api.get("/api/leaderboard?limit=1"),
      ]);
      render(results[0], results[1], results[2]);
      api.hideStatus(status);
    } catch (err) {
      if (err.status === 401) {
        window.location.assign("/login?next=/dashboard");
        return;
      }
      api.showStatus(status, err.message, "error");
    }
  }

  load();
})();
