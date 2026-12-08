// Case view: agent progress, matches with explained scores, the ownership check and the handover.

import { signedIn } from "./auth.js";
import { matchRow } from "./case-match.js";
import { findCase, saveCase } from "./cases-store.js";
import { $, api, copy, focusHeading, h, media, state, toast, view } from "./core.js";
import { STAGES, ago, errorMessage, fmtMs, ref, stageOf, stamp } from "./format.js";
import { field } from "./report-fields.js";
import { route } from "./router.js";

/**
 * A placeholder for a case opened by a signed-in owner (the account proves ownership, no code needed).
 * @param {string} id
 * @returns {import("./types.js").SavedCase}
 */
const blankCase = (id) => ({ id, token: "", kind: "", title: "Case", created: new Date().toISOString() });

/**
 * The case screen for one report; polls every 15 s for updates.
 * @param {string} id
 * @param {URLSearchParams} [params]
 */
export async function renderCase(id, params) {
  const saved = findCase(id) || (signedIn() ? blankCase(id) : null);
  if (!saved) return renderCodeEntry(id);
  if (!$(".case-page", view)) {
    view.replaceChildren(
      h(
        "div",
        { class: "wrap page case-page" },
        h("div", { class: "skeleton", style: "height:64px;margin-bottom:20px" }),
        h("div", { class: "skeleton", style: "height:300px" }),
      ),
    );
  }
  /** @type {import("./types.js").CaseData} */
  let data;
  try {
    data = await api(`/api/reports/${encodeURIComponent(id)}`, { token: saved.token });
  } catch (error) {
    const err = /** @type {Error & { status?: number }} */ (error);
    view.replaceChildren(
      h(
        "div",
        { class: "narrow page" },
        h(
          "div",
          { class: "panel empty" },
          h("h1", { text: err.status === 404 ? "Case not found" : "Couldn't open this case" }),
          h("p", { text: errorMessage(err) }),
          h("a", { class: "btn", href: "#/reports" }, "Back to my reports"),
        ),
      ),
    );
    return;
  }
  saveCase({ ...saved, title: data.report.attributes.title });
  paintCase(id, saved, data, params?.get?.("new") === "1");
  state.lastSnapshot = snapshot(data);
  if (state.poll) clearInterval(state.poll);
  state.poll = setInterval(() => pollCase(id), 15000);
}

/**
 * A fingerprint of what the case screen shows, to notice server-side changes.
 * @param {import("./types.js").CaseData} d
 * @returns {string}
 */
export function snapshot(d) {
  return JSON.stringify([d.report.status, d.notifications.length, d.matches.map((m) => [m.id, m.status])]);
}

/**
 * Refresh the case if something changed (skipped while the user is typing or verifying).
 * @param {string} id
 */
export async function pollCase(id) {
  const saved = findCase(id) || (signedIn() ? blankCase(id) : null);
  if (!saved || document.hidden || $("#verify-dialog").open || document.activeElement?.closest("form")) return;
  try {
    const data = await api(`/api/reports/${encodeURIComponent(id)}`, { token: saved.token });
    if (snapshot(data) !== state.lastSnapshot) {
      state.lastSnapshot = snapshot(data);
      paintCase(id, saved, data, false);
      toast("Your case has an update");
    }
  } catch {
    /* temporary network errors are fine to skip */
  }
}

/**
 * Draw the case: progress, matches, updates and the agent trace.
 * @param {string} id
 * @param {import("./types.js").SavedCase} saved
 * @param {import("./types.js").CaseData} data
 * @param {boolean} isNew whether it was just filed (shows the tracking code callout)
 */
export function paintCase(id, saved, data, isNew) {
  const r = data.report;
  const isLost = r.kind === "lost";
  const stage = stageOf(data);
  const fullCode = `${id}.${saved.token}`;
  const verified = data.matches.find((m) => m.pickup_code);

  const head = h(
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

  const progress = h(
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

  const pickup = verified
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

  const newNote = isNew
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

  const matchesPanel = h(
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

  const updates = h(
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

  const activity = h(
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

  const codePanel = h(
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

  view.replaceChildren(
    h(
      "div",
      { class: "wrap page case-page" },
      h(
        "nav",
        { class: "crumbs", "aria-label": "Breadcrumb" },
        h("a", { href: "#/reports", text: "My reports" }),
        h("span", { text: "/" }),
        h("span", { text: "Case" }),
      ),
      head,
      progress,
      newNote,
      pickup,
      h(
        "div",
        { class: "case-grid" },
        h("div", { class: "stack" }, matchesPanel),
        h("div", { class: "case-side" }, codePanel, updates, activity),
      ),
    ),
  );
  focusHeading();
}

/**
 * Ask for a tracking code to open a case filed on another device.
 * @param {string} id
 */
export function renderCodeEntry(id) {
  const input = h("input", {
    id: "code",
    required: true,
    autocomplete: "off",
    spellcheck: "false",
    placeholder: id ? "Paste your tracking code" : "rep_xxxx.xxxxxxxx",
  });
  view.replaceChildren(
    h(
      "div",
      { class: "narrow page" },
      h(
        "div",
        { class: "page-head" },
        h(
          "div",
          {},
          h("h1", { text: "Open a case" }),
          h("p", { text: "Enter the tracking code you got when you filed the report." }),
        ),
      ),
      h(
        "form",
        {
          class: "panel panel-pad stack",
          onsubmit: (/** @type {import("./types.js").UiEvent} */ e) => {
            e.preventDefault();
            openWithCode(input.value, id);
          },
        },
        field("code", "Tracking code", input, null, true),
        h("div", {}, h("button", { class: "btn btn-primary" }, "Open case")),
      ),
    ),
  );
  focusHeading();
}

/**
 * Open a case from a pasted tracking code (`<id>.<token>`, or just the token for a known ID).
 * @param {string} raw
 * @param {string} [expectedId]
 */
export function openWithCode(raw, expectedId) {
  const value = raw.trim();
  const [id, token] = value.includes(".") ? value.split(".") : [expectedId, value];
  if (!id || !token) {
    toast("That doesn't look like a tracking code.");
    return;
  }
  saveCase({ id, token, kind: "", title: "Case", created: new Date().toISOString() });
  if (location.hash === `#/case/${id}`) route();
  else location.hash = `#/case/${id}`;
}
