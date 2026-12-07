"use strict";

// check-email.html: shows where the link went and handles "Resend".
// index.js saves the address in sessionStorage; it's never put in the URL.

import { requestLink, requestLinkErrorMessage, SENT_EMAIL_KEY } from "./api.js";

const email = sessionStorage.getItem(SENT_EMAIL_KEY);

if (!email) {
  // Opened in a new tab or directly, so there's nothing to resend.
  window.location.replace(url("/"));
} else {
  document.getElementById("recipient-email").textContent = email;

  const form = document.getElementById("resend-form");
  const status = document.getElementById("resend-status");
  const button = form.querySelector('button[type="submit"]');

  const show = (text, state) => {
    status.textContent = text;
    status.hidden = false;
    if (state) status.dataset.state = state;
    else delete status.dataset.state;
  };

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    button.disabled = true;
    try {
      await requestLink(email);
      show("We sent a new link. Only the newest link works.");
    } catch (error) {
      show(requestLinkErrorMessage(error), "error");
    } finally {
      button.disabled = false;
    }
  });
}
