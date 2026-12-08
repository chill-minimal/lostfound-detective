// Admin page building blocks: the filter controls and the reports table.

import { h } from "./core.js";
import { ref, stamp } from "./format.js";

/** @typedef {import("./types.js").AdminRow} AdminRow */

const COLUMNS = ["Ref", "Item", "Type", "College", "Location", "Reported by", "Date", "Status", "Matches"];

/** @type {Record<string, [string, string]>} status label and badge style */
const STATUS = {
  open: ["Open", ""],
  matched: ["Awaiting pickup", "badge-amber"],
  resolved: ["Returned", "badge-green"],
};

/**
 * A labelled filter dropdown.
 * @param {string} label accessible name
 * @param {[string, string][]} options value and text pairs
 * @param {string} value the current value
 * @param {(value: string) => void} onPick
 */
export function filterSelect(label, options, value, onPick) {
  const select = h(
    "select",
    {
      "aria-label": label,
      onchange: (/** @type {import("./types.js").UiEvent} */ e) => onPick(e.target.value),
    },
    options.map(([v, text]) => h("option", { value: v, text })),
  );
  select.value = value;
  return select;
}

/**
 * A search box that reports its value after the user pauses typing.
 * @param {string} value
 * @param {(value: string) => void} onSearch
 * @param {number} [delay] milliseconds to wait after the last keystroke
 */
export function debouncedSearch(value, onSearch, delay = 250) {
  /** @type {ReturnType<typeof setTimeout> | undefined} */
  let timer;
  return h("input", {
    type: "search",
    placeholder: "Search item, name or email",
    value,
    "aria-label": "Search",
    oninput: (/** @type {import("./types.js").UiEvent} */ e) => {
      clearTimeout(timer);
      timer = setTimeout(() => onSearch(e.target.value), delay);
    },
  });
}

/** The empty reports table; rows are filled in by `reportRows`. */
export function reportsTable() {
  return h(
    "div",
    { class: "panel table-wrap" },
    h(
      "table",
      { class: "admin-table" },
      h(
        "thead",
        {},
        h(
          "tr",
          {},
          COLUMNS.map((t) => h("th", { text: t })),
        ),
      ),
      h("tbody", { id: "admin-rows" }),
    ),
  );
}

/**
 * Table rows for the listing, or a single "no results" row.
 * @param {AdminRow[]} rows
 * @returns {HTMLElement[]}
 */
export function reportRows(rows) {
  if (!rows.length) return [messageRow("No reports match these filters.")];
  return rows.map(reportRow);
}

/**
 * A full-width row with a message (empty result or an error).
 * @param {string} text
 */
export function messageRow(text) {
  return h("tr", {}, h("td", { colspan: String(COLUMNS.length), class: "empty", text }));
}

/**
 * One report in the admin listing.
 * @param {AdminRow} r
 */
function reportRow(r) {
  const report = r.report;
  const [statusText, tone] = STATUS[report.status] || [report.status, ""];
  return h(
    "tr",
    {},
    h("td", { class: "ref", text: ref(report.id) }),
    h(
      "td",
      {},
      h("b", { text: report.attributes.title }),
      h("div", { class: "muted small", text: report.description }),
    ),
    h(
      "td",
      {},
      h("span", { class: `badge ${report.kind === "lost" ? "badge-red" : "badge-brand"}`, text: report.kind }),
    ),
    h("td", { text: r.college }),
    h("td", { text: report.zone }),
    h(
      "td",
      {},
      h("div", { text: r.reported_by }),
      h("div", { class: "muted small", text: r.email || "Not signed in" }),
    ),
    h("td", { class: "mono", text: stamp(report.created_at) }),
    h("td", {}, h("span", { class: `badge ${tone}`, text: statusText })),
    h("td", { class: "mono", text: String(r.matches) }),
  );
}
