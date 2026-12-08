// Cases this browser filed, kept in localStorage with their tracking codes.

import { $ } from "./core.js?v=20";

export const CASES_KEY = "lfd.cases.v2";
export function cases() {
  try {
    return JSON.parse(localStorage.getItem(CASES_KEY) || "[]");
  } catch {
    return [];
  }
}
export function saveCase(entry) {
  const list = cases().filter((c) => c.id !== entry.id);
  list.unshift(entry);
  localStorage.setItem(CASES_KEY, JSON.stringify(list.slice(0, 20)));
  updateNavCount();
}
export function forgetCase(id) {
  localStorage.setItem(CASES_KEY, JSON.stringify(cases().filter((c) => c.id !== id)));
  updateNavCount();
}
export const findCase = (id) => cases().find((c) => c.id === id);
export function updateNavCount() {
  const n = cases().length;
  const el = $("#nav-count");
  el.hidden = n === 0;
  el.textContent = String(n);
}
