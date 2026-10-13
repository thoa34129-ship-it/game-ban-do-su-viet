/* Leaderboard page: the top 100 table is server-rendered; this marks the current player's row and shows
 * their rank when they are outside the top 100 (GET /api/leaderboard). Requires api.js. */
(function () {
  "use strict";
  const api = window.BandoApi;
  const table = document.getElementById("leaderboard-table");
  const status = document.getElementById("leaderboard-status");

  function markRow(userId) {
    if (!table || !userId) return false;
    const row = table.querySelector('tr[data-user-id="' + String(userId).replace(/[^0-9]/g, "") + '"]');
    if (!row) return false;
    row.classList.add("is-me");
    const nameCell = row.cells[1];
    if (nameCell) nameCell.appendChild(api.el("span", { className: "tag", text: "Bạn" }));
    return true;
  }

  async function load() {
    try {
      const board = await api.get("/api/leaderboard?limit=100");
      if (!board.me) return;
      if (!markRow(board.me.user_id) && status && !document.getElementById("my-rank-note")) {
        status.textContent =
          "Hạng của bạn: " + board.me.rank + " với " + board.me.total_score + " điểm và " + board.me.total_stars + " sao.";
      }
    } catch (err) {
      if (status) status.textContent = err.message;
    }
  }

  load();
})();
