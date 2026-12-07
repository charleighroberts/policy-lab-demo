// Shared behavior for main.html, main-submitted.html, results.html and check-email.html.
// index.html loads it too; nothing here acts on that page yet (it has no popups or move input).
// Everything here runs in the browser and works without a backend.
// Spots that will need the backend are marked "API call #N" to match each page's key.

(function () {
  "use strict";

  var AFK_LIMIT_MS = 15 * 60 * 1000; // 15 minutes, fixed (matches the AFK popup copy)

  function popup(name) {
    return document.getElementById("popup-" + name);
  }

  function openPopup(name) {
    var dialog = popup(name);
    if (!dialog || dialog.open) return;
    // Only one popup at a time
    document.querySelectorAll("dialog.popup[open]").forEach(function (d) { d.close(); });
    dialog.showModal();
  }

  // ---------- Open / close buttons ----------
  // <button data-open-popup="restart"> opens #popup-restart
  // <button data-close-popup> closes the popup it sits in

  document.addEventListener("click", function (event) {
    var opener = event.target.closest("[data-open-popup]");
    if (opener) {
      event.preventDefault();
      openPopup(opener.getAttribute("data-open-popup"));
      return;
    }

    var closer = event.target.closest("[data-close-popup]");
    if (closer) {
      event.preventDefault();
      closer.closest("dialog").close();
    }
  });

  // The timed-out and signed-out popups can't be dismissed with Esc:
  // the session is over, so the only way forward is signing in again.
  document.querySelectorAll("dialog.popup[data-locked]").forEach(function (dialog) {
    dialog.addEventListener("cancel", function (event) { event.preventDefault(); });
  });

  // Clicking the dark backdrop closes popups that aren't locked (the restart confirmation).
  document.querySelectorAll("dialog.popup:not([data-locked])").forEach(function (dialog) {
    dialog.addEventListener("click", function (event) {
      if (event.target === dialog) dialog.close();
    });
  });

  // ---------- Sign out ----------
  // Mockup pages only; main.html uses [data-sign-out-api] in main.js.
  document.querySelectorAll("[data-sign-out]").forEach(function (button) {
    button.addEventListener("click", function () {
      stopAfkTimer();
      openPopup("signed-out");
    });
  });

  // ---------- AFK timer ----------
  // Shows the timed-out popup after 15 minutes with no mouse, keyboard, scroll or touch activity.
  // When the backend exists, a 401 "session_expired" from any call should also open it.

  var afkTimer = null;
  var ACTIVITY_EVENTS = ["mousemove", "mousedown", "keydown", "scroll", "touchstart", "wheel"];

  function onAfk() {
    stopAfkTimer();
    openPopup("afk");
  }

  function resetAfkTimer() {
    clearTimeout(afkTimer);
    afkTimer = setTimeout(onAfk, AFK_LIMIT_MS);
  }

  function stopAfkTimer() {
    clearTimeout(afkTimer);
    ACTIVITY_EVENTS.forEach(function (type) {
      window.removeEventListener(type, resetAfkTimer, { passive: true });
    });
  }

  if (popup("afk")) {
    ACTIVITY_EVENTS.forEach(function (type) {
      window.addEventListener(type, resetAfkTimer, { passive: true });
    });
    resetAfkTimer();
  }

  // Keep-alive pings (API call #9) are sent by main.js.
  // Used by main.js to open popups and stop the AFK timer.
  window.PolicyLabUI = { openPopup: openPopup, stopAfkTimer: stopAfkTimer };

  // ---------- "Expand" on the submitted move ----------
  document.querySelectorAll("[data-expand]").forEach(function (button) {
    button.addEventListener("click", function () {
      var row = button.closest(".submitted-move");
      var expanded = row.classList.toggle("is-expanded");
      button.textContent = expanded ? "Collapse" : "Expand";
      button.setAttribute("aria-expanded", String(expanded));
    });
  });

  // ---------- Preview a popup without waiting ----------
  // e.g. main.html?popup=afk  |  ?popup=signed-out  |  ?popup=restart
  var preview = new URLSearchParams(window.location.search).get("popup");
  if (preview) openPopup(preview);
})();
