// Sending a report: builds the multipart form, shows progress, and opens the new case.

import { saveCase } from "./cases-store.js";
import { api, busy, h } from "./core.js";
import { errorMessage } from "./format.js";

/**
 * File the report and open its case.
 * @param {import("./types.js").Draft} draft
 * @param {HTMLElement} button
 * @param {HTMLElement} error
 */
export async function submit(draft, button, error) {
  busy(button, true);
  const data = new FormData();
  data.set("kind", draft.kind);
  data.set("description", draft.description.trim());
  data.set("zone", draft.zone);
  data.set("occurred_at", new Date(draft.when).toISOString());
  data.set("contact_name", draft.name.trim());
  if (draft.spot.trim()) data.set("location_detail", draft.spot.trim());
  if (draft.kind === "found") data.set("private_details", draft.secret.trim());
  if (draft.file) data.set("image", draft.file);

  const status = h("p", {
    class: "hint",
    role: "status",
    text: `Checking it against every open ${draft.kind === "lost" ? "found" : "lost"} report. This usually takes under 10 seconds.`,
  });
  button.closest(".form-nav")?.after(status);
  setLabel(button, "Submitting…");
  try {
    const res = await api("/api/reports", { method: "POST", body: data });
    saveCase({
      id: res.report.id,
      token: res.tracking_code,
      kind: res.report.kind,
      title: res.report.attributes.title,
      created: res.report.created_at,
    });
    location.hash = `#/case/${res.report.id}?new=1`;
  } catch (err) {
    status.remove();
    setLabel(button, "Submit report");
    busy(button, false);
    error.textContent = errorMessage(err);
    error.hidden = false;
  }
}

/**
 * Change a button's visible label (its last child; the first is the spinner).
 * @param {HTMLElement} button
 * @param {string} text
 */
function setLabel(button, text) {
  if (button.lastChild) button.lastChild.textContent = text;
}
