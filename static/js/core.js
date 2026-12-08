// Shared helpers: DOM building (XSS-safe, no innerHTML), the API client, formatting and toasts.

import { AUTH_KEY, renderAccount, signedIn } from "./auth.js?v=19";

export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
export const view = $("#view");

export const state = {
  meta: { zones: [], categories: [], ai_enabled: false },
  items: [],
  filters: { q: "", category: "", zone: "", sort: "new" },
  insights: null,
  poll: null,
  claim: null,
};

export function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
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

export function svg(tag, attrs = {}, ...children) {
  const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
  el.append(...children.filter(Boolean));
  return el;
}

export async function api(path, { method = "GET", body, json, token } = {}) {
  const headers = {};
  if (token) headers["X-Tracking-Code"] = token;
  if (signedIn()) headers.Authorization = `Bearer ${state.user.token}`;
  if (json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(json);
  }
  let res;
  try {
    res = await fetch(path, { method, headers, body, signal: AbortSignal.timeout(60000) });
  } catch (err) {
    throw new Error(err.name === "TimeoutError"
      ? "This is taking longer than usual. Please try again."
      : "Can't reach the server. Check your connection and try again.");
  }
  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (res.status === 401 && state.user) {
    state.user = null;
    sessionStorage.removeItem(AUTH_KEY);
    renderAccount();
  }
  if (!res.ok) {
    const err = new Error(readError(data) || `Something went wrong (${res.status}).`);
    err.status = res.status;
    throw err;
  }
  return data;
}

export function readError(data) {
  if (typeof data.detail === "string") return data.detail;
  if (Array.isArray(data.detail) && data.detail[0]) {
    const loc = data.detail[0].loc || [];
    const field = String(loc[loc.length - 1] || "").replace(/_/g, " ");
    return `${field ? `${field[0].toUpperCase()}${field.slice(1)}: ` : ""}${data.detail[0].msg}`;
  }
  return "";
}

export const label = (s) => s.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());
export const pct = (n) => Math.round(n * 100);

export function ago(iso) {
  const mins = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins} min ago`;
  const hours = Math.round(mins / 60);
  if (hours < 24) return `${hours} h ago`;
  const days = Math.round(hours / 24);
  return days === 1 ? "yesterday" : `${days} days ago`;
}

export function toast(message) {
  const el = $("#toast");
  el.textContent = message;
  el.hidden = false;
  clearTimeout(toast.t);
  toast.t = setTimeout(() => { el.hidden = true; }, 3500);
}

export function busy(button, on) {
  button.disabled = on;
  button.classList.toggle("is-busy", on);
}

export async function copy(text) {
  try { await navigator.clipboard.writeText(text); toast("Copied"); }
  catch { toast("Select the text and copy it manually"); }
}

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

export function media(report, cls = "") {
  const cat = report.attributes.category;
  return h("div", { class: `media cat-${cat} ${cls}` },
    report.has_image
      ? h("img", { src: `/api/reports/${encodeURIComponent(report.id)}/image`, alt: "", loading: "lazy" })
      : svg("svg", { viewBox: "0 0 24 24", "aria-hidden": "true" }, svg("path", { d: ICONS[cat] || ICONS.other })));
}


export function focusHeading() {
  const heading = $("h1", view);
  if (heading) { heading.tabIndex = -1; heading.focus({ preventScroll: true }); }
}

export const ref = (id) => `LF-${id.slice(-5).toUpperCase().replace(/[^A-Z0-9]/g, "X")}`;
export const stamp = (iso) => new Date(iso).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
export const fmtMs = (ms) => (ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`);
