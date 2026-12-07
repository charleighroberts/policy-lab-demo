"use strict";

// Sign-in wiring for main.html. Popups and the AFK timer are in sim.js (window.PolicyLabUI).
//   #1 GET  /api/me                 show the signed-in email
//   #7 POST /api/auth/logout        Sign out, then the signed-out popup
//   #8 POST /api/auth/request-link  "Sign in again" in both popups
//   #9 POST /api/session/ping       keep the server session alive while active
// main-submitted.html / results.html can reuse this later with the same data-* attributes.

import { ApiError, getMe, logout, pingSession } from "./api.js";

const ui = window.PolicyLabUI;

// Same events as sim.js's AFK timer, so server and page time out together.
const ACTIVITY_EVENTS = ["mousemove", "mousedown", "keydown", "scroll", "touchstart", "wheel"];
const PING_INTERVAL_MS = 60 * 1000;

let sessionOver = false;
// Loading /main already counted as activity.
let lastPing = Date.now();

function endSession(popupName) {
  if (sessionOver) return;
  sessionOver = true;
  ACTIVITY_EVENTS.forEach((type) => window.removeEventListener(type, onActivity));
  ui.stopAfkTimer();
  ui.openPopup(popupName);
}

// 401 = server session is gone.
function handleSignedOut(error) {
  if (error instanceof ApiError && error.status === 401) {
    endSession("afk");
    return true;
  }
  return false;
}

// ---------- #1: who is signed in ----------
getMe()
  .then(({ email, label }) => {
    // Guests and the developer account have a made-up address, so show the label.
    document.querySelectorAll("[data-signed-in-email]").forEach((element) => {
      element.textContent = label || email;
    });
  })
  .catch((error) => {
    if (!handleSignedOut(error)) console.error("Could not load the signed-in account", error);
  });

// ---------- #9: keep-alive ----------
function onActivity() {
  const now = Date.now();
  // Don't revive the session behind a signed-out/timed-out popup.
  if (sessionOver || document.querySelector("dialog.popup[data-locked][open]")) return;
  if (now - lastPing < PING_INTERVAL_MS) return;
  lastPing = now;
  pingSession().catch((error) => {
    // Network error: try again on the next activity.
    if (!handleSignedOut(error)) lastPing = 0;
  });
}

ACTIVITY_EVENTS.forEach((type) => window.addEventListener(type, onActivity, { passive: true }));

// ---------- #7: sign out ----------
document.querySelectorAll("[data-sign-out-api]").forEach((button) => {
  const label = button.textContent;
  button.addEventListener("click", async () => {
    button.disabled = true;
    try {
      await logout();
      endSession("signed-out");
    } catch (error) {
      if (!handleSignedOut(error)) {
        button.textContent = "Sign out failed. Try again";
        button.disabled = false;
        setTimeout(() => { button.textContent = label; }, 4000);
      }
    }
  });
});

// "Sign in again" in both popups is a plain link to the sign-in page, which
// offers every way in (there is more than one now, so no link is sent here).
