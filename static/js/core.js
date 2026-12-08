// Shared helpers: DOM building (XSS-safe, no innerHTML), the API client, formatting and toasts.

import { AUTH_KEY, renderAccount, signedIn } from "./auth.js";
import { readError } from "./format.js";

/** @typedef {import("./types.js").El} El */

/**
 * First element matching a selector.
 * @param {string} sel
 * @param {ParentNode} [root]
 * @returns {El}
 */
export const $ = (sel, root = document) => /** @type {El} */ (root.querySelector(sel));

/**
 * Every element matching a selector.
 * @param {string} sel
 * @param {ParentNode} [root]
 * @returns {El[]}
 */
export const $$ = (sel, root = document) => /** @type {El[]} */ ([...root.querySelectorAll(sel)]);

/** The element every screen renders into. */
export const view = $("#view");

/** @type {import("./types.js").AppState} */
export const state = {
  meta: { zones: [], categories: [], ai_enabled: false },
  items: [],
  filters: { q: "", category: "", zone: "", sort: "new" },
  insights: null,
  poll: null,
  claim: null,
};

/**
 * Build an element. Text always goes through textContent, so user data is never parsed as HTML.
 * @param {string} tag
 * @param {Record<string, any>} [attrs] `class`, `text`, `style`, `on<event>` handlers or plain attributes
 * @param {...any} children nodes, strings, arrays of either, or null to skip
 * @returns {El}
 */
export function h(tag, attrs = {}, ...children) {
  const el = /** @type {El} */ (document.createElement(tag));
  for (const [key, value] of Object.entries(attrs)) {
    if (value === null || value === undefined || value === false) continue;
    if (key === "class") el.className = value;
    else if (key === "text") el.textContent = value;
    else if (key === "style") el.style.cssText = value;
    else if (key.startsWith("on")) el.addEventListener(key.slice(2), value);
    else el.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children.flat(Infinity)) {
    if (child === null || child === undefined || child === false) continue;
    el.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return el;
}

/**
 * Build an SVG element.
 * @param {string} tag
 * @param {Record<string, string | number>} [attrs]
 * @param {...(Node | null | undefined | false)} children
 * @returns {SVGElement}
 */
export function svg(tag, attrs = {}, ...children) {
  const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, String(v));
  el.append(.../** @type {Node[]} */ (children.filter(Boolean)));
  return el;
}

/**
 * Call the JSON API. Adds the tracking code and Google token, and turns errors into readable messages.
 * @param {string} path
 * @param {{ method?: string, body?: BodyInit, json?: unknown, token?: string }} [options]
 * @returns {Promise<any>} the parsed JSON body, or null for 204 responses
 */
export async function api(path, { method = "GET", body, json, token } = {}) {
  /** @type {Record<string, string>} */
  const headers = {};
  if (token) headers["X-Tracking-Code"] = token;
  if (signedIn() && state.user) headers.Authorization = `Bearer ${state.user.token}`;
  if (json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(json);
  }
  let res;
  try {
    res = await fetch(path, { method, headers, body, signal: AbortSignal.timeout(60000) });
  } catch (err) {
    throw new Error(
      err instanceof Error && err.name === "TimeoutError"
        ? "This is taking longer than usual. Please try again."
        : "Can't reach the server. Check your connection and try again.",
    );
  }
  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (res.status === 401 && state.user) {
    state.user = null;
    sessionStorage.removeItem(AUTH_KEY);
    renderAccount();
  }
  if (!res.ok) {
    throw Object.assign(new Error(readError(data) || `Something went wrong (${res.status}).`), { status: res.status });
  }
  return data;
}

let toastTimer = 0;

/**
 * Show a short status message (announced by screen readers through the toast's live region).
 * @param {string} message
 */
export function toast(message) {
  const el = $("#toast");
  el.textContent = message;
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    el.hidden = true;
  }, 3500);
}

/**
 * Disable a button and show its spinner while work is in flight.
 * @param {HTMLElement | null} button
 * @param {boolean} on
 */
export function busy(button, on) {
  if (!(button instanceof HTMLButtonElement)) return;
  button.disabled = on;
  button.classList.toggle("is-busy", on);
}

/**
 * Copy text to the clipboard and confirm with a toast.
 * @param {string} text
 */
export async function copy(text) {
  try {
    await navigator.clipboard.writeText(text);
    toast("Copied");
  } catch {
    toast("Select the text and copy it manually");
  }
}

/** @type {Record<string, string>} SVG path data for each item category */
export const ICONS = {
  electronics: "M4 5h16v11H4z M2 19h20",
  id_card: "M3 6h18v12H3z M6 10h5 M6 14h7 M15 10h3v4h-3z",
  wallet: "M3 7h15a3 3 0 0 1 3 3v8H3z M3 7l12-3v3 M16 13h2",
  keys: "M12 12a4 4 0 1 1-8 0a4 4 0 1 1 8 0z M12 12h9 M18 12v3 M15 12v2",
  bag: "M5 8h14l-1 12H6z M9 8V6a3 3 0 0 1 6 0v2",
  books: "M4 5h6a2 2 0 0 1 2 2v13a2 2 0 0 0-2-2H4z M20 5h-6a2 2 0 0 0-2 2v13a2 2 0 0 1 2-2h6z",
  clothing: "M8 4 3 7l2 4 3-1v10h8V10l3 1 2-4-5-3a4 4 0 0 1-8 0z",
  accessories: "M3 13a3 3 0 1 0 6 0a3 3 0 1 0-6 0z M15 13a3 3 0 1 0 6 0a3 3 0 1 0-6 0z M9 13h6",
  bottle: "M10 2h4v3l2 3v13H8V8l2-3z M8 12h8",
  other: "M4 8l8-4 8 4v8l-8 4-8-4z M4 8l8 4 8-4 M12 12v8",
};

/**
 * A report's photo, or its category icon when there is no photo.
 * @param {import("./types.js").Report} report
 * @param {string} [cls]
 * @returns {El}
 */
export function media(report, cls = "") {
  const cat = report.attributes.category;
  return h(
    "div",
    { class: `media cat-${cat} ${cls}` },
    report.has_image
      ? h("img", {
          src: `/api/reports/${encodeURIComponent(report.id)}/image`,
          alt: `Photo of ${report.attributes.title}`,
          loading: "lazy",
        })
      : svg("svg", { viewBox: "0 0 24 24", "aria-hidden": "true" }, svg("path", { d: ICONS[cat] || ICONS.other })),
  );
}

export function focusHeading() {
  const heading = $("h1", view);
  if (heading) {
    heading.tabIndex = -1;
    heading.focus({ preventScroll: true });
  }
}
