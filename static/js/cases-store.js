// Cases this browser filed, kept in localStorage with their tracking codes.

import { $ } from "./core.js";

/** @typedef {import("./types.js").SavedCase} SavedCase */

export const CASES_KEY = "lfd.cases.v2";

/**
 * Cases saved on this device, newest first (unreadable storage counts as none).
 * @returns {SavedCase[]}
 */
export function cases() {
  try {
    return JSON.parse(localStorage.getItem(CASES_KEY) || "[]");
  } catch {
    return [];
  }
}

/**
 * Remember a case (keeps the 20 most recent).
 * @param {SavedCase} entry
 */
export function saveCase(entry) {
  const list = cases().filter((c) => c.id !== entry.id);
  list.unshift(entry);
  localStorage.setItem(CASES_KEY, JSON.stringify(list.slice(0, 20)));
  updateNavCount();
}

/**
 * Forget a case, e.g. after the server says it no longer exists.
 * @param {string} id
 */
export function forgetCase(id) {
  localStorage.setItem(CASES_KEY, JSON.stringify(cases().filter((c) => c.id !== id)));
  updateNavCount();
}

/** @param {string} id @returns {SavedCase | undefined} */
export const findCase = (id) => cases().find((c) => c.id === id);

/** Show how many cases are saved on the My cases tab. */
export function updateNavCount() {
  const n = cases().length;
  const el = $("#nav-count");
  el.hidden = n === 0;
  el.textContent = String(n);
}
