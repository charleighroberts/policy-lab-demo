"use strict";

// All browser-to-API calls go through here. Every POST must send the csrftoken
// cookie as X-CSRFToken or Django returns 403. Endpoints: docs/ISSUE-19-MAGIC-LINK-LOGIN.md

// Email the link was sent to. sessionStorage (this tab only) keeps it out of URLs and logs.
export const SENT_EMAIL_KEY = "policylab.sentEmail";

export class ApiError extends Error {
  constructor(status, code) {
    super(`Request failed: ${status}`);
    this.status = status;
    this.code = code; // e.g. "rate_limited", "invalid_email", "session_expired"
  }
}

function meta(name) {
  const element = document.querySelector(`meta[name="${name}"]`);
  return element ? element.content : "";
}

// Where the app lives. "" at the top of a site, or a folder such as "/AISLURMproject/app".
const ROOT = meta("app-root").replace(/\/$/, "");

// Turns an app path ("/main") into the address the browser must use.
export function url(path) {
  return ROOT + path;
}

// Each page carries the token in <meta name="csrf-token"> (pages/_head.html).
// Older pages without it fall back to the cookie.
function csrfToken() {
  const fromPage = meta("csrf-token");
  if (fromPage) return fromPage;
  const cookie = document.cookie.split("; ").find((part) => part.startsWith("csrftoken="));
  return cookie ? decodeURIComponent(cookie.slice("csrftoken=".length)) : "";
}

async function errorFrom(response) {
  let code = "";
  try {
    code = (await response.json()).error || "";
  } catch {
    // No JSON body (for example Django's 403 page).
  }
  return new ApiError(response.status, code);
}

async function getJson(path) {
  const response = await fetch(url(path), {
    headers: { Accept: "application/json" },
    cache: "no-store",
  });
  if (!response.ok) throw await errorFrom(response);
  return response.json();
}

async function post(path, body) {
  const headers = { Accept: "application/json", "X-CSRFToken": csrfToken() };
  const options = { method: "POST", headers, cache: "no-store", credentials: "same-origin" };
  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  const response = await fetch(url(path), options);
  if (!response.ok) throw await errorFrom(response);
}

export async function getStatus() {
  const data = await getJson("/api/status/");
  if (data.status !== "available") throw new Error("Unexpected status response");
  return data;
}

// API #8. Succeeds for any valid address, approved or not. Throws ApiError 429 / 400.
export function requestLink(email) {
  return post("/api/auth/request-link", { email });
}

// API #1. Returns { email }; throws ApiError 401 if signed out or timed out.
export function getMe() {
  return getJson("/api/me");
}

// API #7.
export function logout() {
  return post("/api/auth/logout");
}

// API #9. Tells the server the student is active (restarts the 15-minute timer).
export function pingSession() {
  return post("/api/session/ping");
}

// API #2. Returns { scenario, round, rounds, finished, opponents, history }.
// The simulation pages are filled in by the server, so nothing calls this yet;
// it is here for a page that wants to update without reloading.
export function getCurrentRun() {
  return getJson("/api/runs/current");
}

// A short message for the student when requestLink fails.
export function requestLinkErrorMessage(error) {
  if (error instanceof ApiError) {
    if (error.status === 429) return "Please wait a minute before requesting another link.";
    if (error.status === 400) return "Enter a valid email address.";
    if (error.status === 403) return "This page has expired. Reload it and try again.";
  }
  return "Something went wrong. Please try again in a moment.";
}
