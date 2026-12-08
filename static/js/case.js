// Case view: agent progress, matches with explained scores, the ownership check and the handover.

import { signedIn } from "./auth.js";
import { findCase, saveCase } from "./cases-store.js";
import {
  caseHead,
  caseProgress,
  matchesPanel,
  newCaseNote,
  pickupPanel,
  processingLog,
  trackingCodePanel,
  updatesPanel,
} from "./case-sections.js";
import { $, api, focusHeading, h, state, toast, view } from "./core.js";
import { errorMessage } from "./format.js";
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
      caseHead(data),
      caseProgress(data),
      newCaseNote(isNew),
      pickupPanel(data),
      h(
        "div",
        { class: "case-grid" },
        h("div", { class: "stack" }, matchesPanel(id, saved, data)),
        h(
          "div",
          { class: "case-side" },
          trackingCodePanel(`${id}.${saved.token}`),
          updatesPanel(data),
          processingLog(data),
        ),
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
