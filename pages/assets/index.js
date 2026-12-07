"use strict";

import { getStatus, requestLink, requestLinkErrorMessage, SENT_EMAIL_KEY, url } from "./api.js";

const indicator = document.getElementById("server-status");

if (indicator) {
  getStatus()
    .then(() => {
      indicator.textContent = "Connection to server: active";
      indicator.dataset.state = "available";
    })
    .catch(() => {
      indicator.textContent = "Connection to server failed. Try again later.";
      indicator.dataset.state = "error";
    });
}

// ---------- Invite form: API call #8 ----------
const form = document.getElementById("invite-form");
const input = document.getElementById("student-email");
const hint = document.getElementById("email-hint");

function showHint(text, state) {
  hint.textContent = text;
  if (state) hint.dataset.state = state;
  else delete hint.dataset.state;
}

if (form && input && hint) {
  // Set by /auth/verify when a link is expired, used or invalid.
  const params = new URLSearchParams(window.location.search);
  if (params.get("link") === "expired") {
    showHint("That sign-in link has expired or was already used. Enter your email to get a new one.", "error");
    window.history.replaceState(null, "", window.location.pathname);
  }

  const button = form.querySelector('button[type="submit"]');

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const email = input.value.trim();
    button.disabled = true;
    try {
      await requestLink(email);
      sessionStorage.setItem(SENT_EMAIL_KEY, email);
      window.location.assign(url("/check-email"));
    } catch (error) {
      showHint(requestLinkErrorMessage(error), "error");
      button.disabled = false;
    }
  });
}
