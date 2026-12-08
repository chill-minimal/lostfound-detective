// Case screen sections: header, progress, pickup, matches, updates, processing log and tracking code.

import { matchRow } from "./case-match.js";
import { copy, h, media } from "./core.js";
import { STAGES, ago, fmtMs, ref, stageOf, stamp } from "./format.js";

/**
 * Title, reference and who reported it.
 * @param {import("./types.js").CaseData} data
 */
export function caseHead(data) {
  const r = data.report;
  const isLost = r.kind === "lost";
  return h(
    "div",
    { class: "case-head" },
    media(r, "thumb"),
    h(
      "div",
      {},
      h("p", { class: "ref", text: `${isLost ? "Lost item" : "Found item"} · ${ref(r.id)}` }),
      h("h1", { text: r.attributes.title }),
      h("p", { class: "meta", text: `${r.zone} · reported ${stamp(r.created_at)} by ${data.contact_name}` }),
    ),
  );
}

/**
 * The four-stage progress bar.
 * @param {import("./types.js").CaseData} data
 */
export function caseProgress(data) {
  const r = data.report;
  const stage = stageOf(data);
  return h(
    "ol",
    { class: "panel progress", "aria-label": "Case progress" },
    STAGES[r.kind].map((s, i) =>
      h(
        "li",
        {
          "data-state": i < stage || stage === 3 ? "done" : i === stage ? "current" : "todo",
          "aria-current": i === stage ? "step" : null,
        },
        s,
      ),
    ),
  );
}

/**
 * The pickup code and place, once ownership is verified (otherwise nothing).
 * @param {import("./types.js").CaseData} data
 */
export function pickupPanel(data) {
  const verified = data.matches.find((m) => m.pickup_code);
  return verified
    ? h(
        "section",
        { class: "pickup", "aria-labelledby": "pickup-title" },
        h(
          "div",
          {},
          h("h2", { id: "pickup-title", text: "Ready to collect" }),
          h("p", { text: `Go to ${verified.handover_location} and show this code.` }),
        ),
        h("code", { text: verified.pickup_code }),
      )
    : null;
}

/**
 * A one-time note after filing, pointing at the tracking code.
 * @param {boolean} isNew
 */
export function newCaseNote(isNew) {
  return isNew
    ? h(
        "div",
        { class: "callout", style: "margin-bottom:20px" },
        h(
          "div",
          {},
          h("b", { text: "Report submitted. " }),
          "Copy the tracking code on the right if you want to check this from another phone or laptop.",
        ),
      )
    : null;
}

/**
 * Candidate matches (or owners), each with its score, reasons and next action.
 * @param {string} id
 * @param {import("./types.js").SavedCase} saved
 * @param {import("./types.js").CaseData} data
 */
export function matchesPanel(id, saved, data) {
  const isLost = data.report.kind === "lost";
  return h(
    "section",
    { class: "panel", "aria-labelledby": "matches-title" },
    h(
      "h2",
      { class: "panel-title", id: "matches-title" },
      isLost ? "Possible matches" : "Possible owners",
      h("span", { class: "muted", text: data.matches.length ? `${data.matches.length} found` : "" }),
    ),
    data.matches.length
      ? h(
          "div",
          {},
          data.matches.map((m) => matchRow(m, id, saved, isLost)),
        )
      : h(
          "div",
          { class: "empty" },
          h("h3", { text: isLost ? "No match yet" : "No owner yet" }),
          h("p", {
            text: isLost
              ? "Every item handed in from now on is checked against your report. This page refreshes by itself."
              : "When the owner reports it lost, they'll show up here. This page refreshes by itself.",
          }),
        ),
  );
}

/**
 * Notifications sent about this report.
 * @param {import("./types.js").CaseData} data
 */
export function updatesPanel(data) {
  return h(
    "section",
    { class: "panel", "aria-labelledby": "updates-title" },
    h("h2", { class: "panel-title", id: "updates-title", text: "Updates" }),
    data.notifications.length
      ? h(
          "ul",
          { class: "updates" },
          data.notifications.map((n) =>
            h("li", {}, n.message, h("time", { datetime: n.created_at, text: ago(n.created_at) })),
          ),
        )
      : h("p", { class: "empty", style: "padding:20px", text: "No updates yet." }),
  );
}

/**
 * Every agent step with its timing: the transparent trace of the workflow.
 * @param {import("./types.js").CaseData} data
 */
export function processingLog(data) {
  return h(
    "section",
    { class: "panel", "aria-labelledby": "activity-title" },
    h(
      "h2",
      { class: "panel-title", id: "activity-title" },
      "Processing log",
      h("span", { class: "muted", text: `${data.trace.length} steps` }),
    ),
    h(
      "ol",
      { class: "activity" },
      data.trace.map((e) =>
        h(
          "li",
          { class: e.agent === "Coordinator agent" ? "" : "is-ai" },
          h(
            "div",
            {},
            h(
              "div",
              { class: "who" },
              h("b", { text: e.agent }),
              e.duration_ms !== null && e.duration_ms !== undefined
                ? h("span", { class: "ms", text: fmtMs(e.duration_ms) })
                : null,
            ),
            h("div", { class: "what", text: e.action }),
            e.detail ? h("div", { class: "why", text: e.detail }) : null,
          ),
        ),
      ),
    ),
  );
}

/**
 * The tracking code with a copy button.
 * @param {string} fullCode `<report id>.<token>`
 */
export function trackingCodePanel(fullCode) {
  return h(
    "section",
    { class: "panel panel-pad stack", "aria-labelledby": "code-title" },
    h("h2", { id: "code-title", class: "label", text: "Tracking code" }),
    h(
      "div",
      { class: "code-row" },
      h("code", { text: fullCode }),
      h("button", { class: "btn btn-sm", onclick: () => copy(fullCode) }, "Copy"),
    ),
    h("p", { class: "hint", text: "Keep it private. Anyone with it can act on this report." }),
  );
}
