// My cases: every case filed from this browser or Google account.

import { accountChip, authEnabled, signInButton, signedIn } from "./auth.js";
import { openWithCode } from "./case.js";
import { cases, forgetCase, saveCase } from "./cases-store.js";
import { $, api, focusHeading, h, media, view } from "./core.js";
import { STAGES, ago, stageOf } from "./format.js";

/** My cases: every case filed from this device or Google account, with live status. */
export async function renderReports() {
  if (signedIn()) {
    try {
      const mine = await api("/api/me/reports");
      const known = new Set(cases().map((c) => c.id));
      for (const r of mine.reverse()) {
        if (!known.has(r.report.id)) {
          saveCase({
            id: r.report.id,
            token: "",
            kind: r.report.kind,
            title: r.report.attributes.title,
            created: r.report.created_at,
          });
        }
      }
    } catch {
      /* fall back to cases saved on this device */
    }
  }
  const list = cases();
  const codeInput = h("input", {
    id: "open-code",
    placeholder: "Paste a tracking code",
    autocomplete: "off",
    spellcheck: "false",
    "aria-label": "Tracking code",
  });
  view.replaceChildren(
    h(
      "div",
      { class: "wrap page" },
      h(
        "div",
        { class: "page-head" },
        h(
          "div",
          {},
          h("h1", { text: "My cases" }),
          h("p", {
            text: signedIn()
              ? "Everything you've reported with this Google account."
              : authEnabled()
                ? "Cases filed from this device. Sign in to see them everywhere."
                : "Cases filed from this device. Paste a tracking code to open one from another device.",
          }),
        ),
        h(
          "form",
          {
            class: "open-code",
            onsubmit: (/** @type {SubmitEvent} */ e) => {
              e.preventDefault();
              openWithCode(codeInput.value);
            },
          },
          codeInput,
          h("button", { class: "btn" }, "Open"),
        ),
      ),
      list.length
        ? h(
            "ul",
            { class: "panel case-list", id: "case-list" },
            list.map((c) =>
              h(
                "li",
                {},
                h(
                  "a",
                  { class: "case-row", href: `#/case/${c.id}` },
                  h("div", { class: "media thumb", id: `t-${c.id}` }),
                  h(
                    "div",
                    {},
                    h("b", { text: c.title }),
                    h("div", { class: "meta", id: `m-${c.id}`, text: `Filed ${ago(c.created)}` }),
                  ),
                  h("span", { id: `s-${c.id}`, class: "badge badge-plain", text: "…" }),
                  h("span", { class: "btn btn-sm", "aria-hidden": "true" }, "Open"),
                ),
              ),
            ),
          )
        : h(
            "div",
            { class: "panel empty" },
            h("h3", { text: "No reports yet" }),
            h("p", { text: "When you report a lost or found item, it shows up here." }),
            h("a", { class: "btn btn-primary", href: "#/report" }, "Report an item"),
          ),
    ),
  );
  if (authEnabled()) {
    const slot = h("div", { class: "account-slot" });
    $(".page-head", view).after(slot);
    if (signedIn()) slot.replaceChildren(accountChip(true));
    else signInButton(slot);
  }
  focusHeading();

  await Promise.all(
    list.map(async (c) => {
      try {
        const d = await api(`/api/reports/${encodeURIComponent(c.id)}`, { token: c.token });
        const stage = stageOf(d);
        const name = STAGES[d.report.kind][stage];
        const tone = stage >= 2 ? "badge-green" : stage === 1 ? "badge-amber" : "";
        const badge = $(`#s-${c.id}`);
        badge.className = `badge ${tone}`;
        badge.textContent = name;
        $(`#m-${c.id}`).textContent =
          `${d.report.kind === "lost" ? "Lost" : "Found"} at ${d.report.zone} · ${ago(d.report.created_at)} · ${d.matches.length} ${d.matches.length === 1 ? "match" : "matches"}`;
        $(`#t-${c.id}`).replaceWith(media(d.report, "thumb"));
        if (c.title !== d.report.attributes.title)
          saveCase({ ...c, title: d.report.attributes.title, kind: d.report.kind });
      } catch (error) {
        const err = /** @type {Error & { status?: number }} */ (error);
        if (err.status === 404) {
          // the report no longer exists: drop it from this device
          forgetCase(c.id);
          $(`#s-${c.id}`)?.closest("li")?.remove();
          return;
        }
        const badge = $(`#s-${c.id}`);
        if (badge) {
          badge.className = "badge badge-red";
          badge.textContent = err.status === 403 ? "No access" : "Offline";
        }
      }
    }),
  );
}
