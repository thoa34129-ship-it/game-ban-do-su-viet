/* /play wrapper (§B5.2): keep keyboard focus on the game iframe and offer fullscreen. */
(function () {
  "use strict";
  const frame = document.getElementById("game-frame");
  if (!frame) return;
  const button = document.getElementById("fullscreen-button");
  const status = document.getElementById("play-status");

  function focusGame() {
    try {
      frame.focus();
      if (frame.contentWindow) frame.contentWindow.focus();
    } catch (e) {
      /* the iframe document is not ready yet */
    }
  }

  frame.addEventListener("load", focusGame);
  frame.addEventListener("click", focusGame);
  frame.addEventListener("mouseenter", function () {
    if (document.activeElement === document.body) focusGame();
  });
  focusGame();

  if (button) {
    const canFullscreen = typeof frame.requestFullscreen === "function";
    if (!canFullscreen) {
      button.disabled = true;
      if (status) status.textContent = "Trình duyệt này không hỗ trợ chế độ toàn màn hình.";
    }
    button.addEventListener("click", function () {
      if (!canFullscreen) return;
      frame
        .requestFullscreen()
        .then(focusGame)
        .catch(function () {
          if (status) status.textContent = "Không bật được chế độ toàn màn hình.";
        });
    });
    document.addEventListener("fullscreenchange", function () {
      if (!document.fullscreenElement) focusGame();
    });
  }
})();
