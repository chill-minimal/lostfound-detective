// Report flow: three short steps, photo shrinking in the browser, and inline validation.

import { authEnabled, signInButton, signInGate, signedIn } from "./auth.js?v=20";
import { saveCase } from "./cases-store.js?v=20";
import { $, api, busy, h, state, svg, view } from "./core.js?v=20";
import { localInput } from "./format.js?v=20";
import { field, photoPicker, validateStep } from "./report-fields.js?v=20";

export const STEPS = ["Item", "Where & when", "Your details"];

export async function renderReport(params) {
  const kind = params.get("kind") === "found" ? "found" : "lost";
  if (state.meta.sign_in_required && !signedIn()) {
    return signInGate(
      kind === "found" ? "Sign in to hand in an item" : "Sign in to report a lost item",
      "Reports are linked to your Google account, so you can follow them from any device and nobody else can claim in your name.",
    );
  }
  const fromItem = state.items.find((it) => it.id === params.get("item"));
  const draft = {
    kind,
    description: fromItem ? `${fromItem.attributes.title}. ` : "",
    zone: fromItem ? fromItem.zone : "",
    when: localInput(new Date()),
    spot: "",
    name: state.user?.name || "",
    secret: "",
    file: null,
  };
  let step = 0;

  const root = h("div", { class: "narrow page" });
  view.replaceChildren(root);

  function paint() {
    const isFound = draft.kind === "found";
    const stepsEl = h(
      "ol",
      { class: "steps", "aria-label": "Progress" },
      STEPS.map((s, i) =>
        h(
          "li",
          {
            "data-state": i < step ? "done" : i === step ? "current" : "todo",
            "aria-current": i === step ? "step" : null,
          },
          `${i + 1}. ${s}`,
        ),
      ),
    );

    const kindSwitch = h(
      "div",
      { class: "kind-switch", role: "radiogroup", "aria-label": "Report type" },
      [
        ["lost", "I lost something"],
        ["found", "I found something"],
      ].map(([v, t]) =>
        h(
          "div",
          { class: "kind-opt" },
          h("input", {
            type: "radio",
            name: "kind",
            id: `kind-${v}`,
            value: v,
            checked: draft.kind === v,
            onchange: () => {
              draft.kind = v;
              history.replaceState(null, "", `#/report?kind=${v}`);
              paint();
            },
          }),
          h("label", { for: `kind-${v}`, text: t }),
        ),
      ),
    );

    let body;
    if (step === 0) {
      body = h(
        "fieldset",
        {},
        h("legend", { text: isFound ? "What did you find?" : "What did you lose?" }),
        photoPicker(draft),
        field(
          "description",
          "Description",
          h(
            "textarea",
            {
              id: "description",
              required: true,
              minlength: "10",
              maxlength: "1000",
              placeholder: isFound
                ? "e.g. Blue steel water bottle with a dent on the cap"
                : "e.g. Black HP laptop charger with a braided cable",
              "aria-describedby": "description-hint",
              oninput: (e) => {
                draft.description = e.target.value;
              },
            },
            draft.description,
          ),
          "Colour, brand, size, stickers, scratches. English, Telugu, Hindi and Tamil all work.",
          true,
        ),
      );
    } else if (step === 1) {
      body = h(
        "fieldset",
        {},
        h("legend", { text: isFound ? "Where and when did you find it?" : "Where and when did you lose it?" }),
        h(
          "div",
          { class: "row" },
          field(
            "zone",
            "Location",
            h(
              "select",
              {
                id: "zone",
                required: true,
                onchange: (e) => {
                  draft.zone = e.target.value;
                },
              },
              h("option", { value: "", text: "Choose a place" }),
              state.meta.zones.map((z) => h("option", { value: z, text: z, selected: z === draft.zone })),
            ),
            null,
            true,
          ),
          field(
            "when",
            isFound ? "Found on" : "Lost on",
            h("input", {
              id: "when",
              type: "datetime-local",
              required: true,
              value: draft.when,
              max: localInput(new Date()),
              oninput: (e) => {
                draft.when = e.target.value;
              },
            }),
            null,
            true,
          ),
        ),
        field(
          "spot",
          isFound ? "Where is it now?" : "Exact spot",
          h("input", {
            id: "spot",
            maxlength: "120",
            value: draft.spot,
            placeholder: isFound ? "e.g. Handed to the library front desk" : "e.g. 2nd floor reading hall",
            oninput: (e) => {
              draft.spot = e.target.value;
            },
          }),
          isFound ? "Only shared with the owner after they're verified." : null,
        ),
      );
    } else {
      body = h(
        "fieldset",
        {},
        h("legend", { text: "Your details" }),
        field(
          "name",
          "Your name",
          h("input", {
            id: "name",
            required: true,
            minlength: "2",
            maxlength: "60",
            autocomplete: "name",
            value: draft.name,
            oninput: (e) => {
              draft.name = e.target.value;
            },
          }),
          null,
          true,
        ),
        isFound
          ? field(
              "secret",
              "A detail only the owner would know",
              h(
                "textarea",
                {
                  id: "secret",
                  required: true,
                  minlength: "8",
                  maxlength: "500",
                  placeholder: "e.g. The lock screen shows a cat; there's a crack near the charging port",
                  oninput: (e) => {
                    draft.secret = e.target.value;
                  },
                },
                draft.secret,
              ),
              h(
                "span",
                { class: "secret-note" },
                svg(
                  "svg",
                  { viewBox: "0 0 24 24", "aria-hidden": "true" },
                  svg("path", { d: "M12 3l7 3v5c0 4.5-3 8.3-7 10-4-1.7-7-5.5-7-10V6z" }),
                ),
                "This is never shown on the site. Anyone claiming the item is asked about it, so only the owner can collect.",
              ),
              true,
            )
          : null,
        h("h3", { class: "label", text: "Check your report" }),
        h(
          "dl",
          { class: "review" },
          reviewRow("Type", isFound ? "Found item" : "Lost item", null),
          reviewRow("Photo", draft.file ? draft.file.name : "None", 0),
          reviewRow("Description", draft.description, 0),
          reviewRow("Location", [draft.zone, draft.spot].filter(Boolean).join(" · "), 1),
          reviewRow(
            isFound ? "Found on" : "Lost on",
            new Date(draft.when).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }),
            1,
          ),
        ),
      );
    }

    const error = h("p", { class: "form-error", id: "form-error", role: "alert", hidden: true });
    const back =
      step > 0
        ? h(
            "button",
            {
              type: "button",
              class: "btn",
              onclick: () => {
                step -= 1;
                paint();
              },
            },
            "Back",
          )
        : h("a", { class: "btn", href: "#/" }, "Cancel");
    const next = h(
      "button",
      { type: "submit", class: "btn btn-primary", id: "next" },
      h("span", { class: "spinner", "aria-hidden": "true" }),
      h("span", { text: step < 2 ? "Continue" : "Submit report" }),
    );

    const form = h(
      "form",
      {
        novalidate: true,
        onsubmit: async (e) => {
          e.preventDefault();
          if (!validateStep(form, error, draft)) return;
          if (step < 2) {
            step += 1;
            paint();
            return;
          }
          await submit(draft, next, error);
        },
      },
      body,
      error,
      h("div", { class: "form-nav" }, back, next),
    );

    const signInHint =
      authEnabled() && !signedIn()
        ? h(
            "div",
            { class: "signin-hint" },
            h("p", { text: "Sign in to follow this report from any device. Optional." }),
            h("div", { class: "signin-slot" }),
          )
        : null;
    // replaceChildren would print "null" for skipped parts, so drop them first.
    root.replaceChildren(
      ...[
        h(
          "div",
          { class: "page-head" },
          h(
            "div",
            {},
            h("h1", { text: isFound ? "Report a found item" : "Report a lost item" }),
            h("p", {
              text: signedIn()
                ? `Filing as ${state.user.name}. It will appear in My cases on any device.`
                : "You'll get a tracking code to follow up on this report.",
            }),
          ),
        ),
        signInHint,
        step === 0 ? kindSwitch : null,
        stepsEl,
        h("div", { class: "panel panel-pad" }, form),
      ].filter(Boolean),
    );
    const slot = $(".signin-slot", root);
    if (slot) signInButton(slot, 220);
    $("textarea, select, input:not([type=radio]):not([type=file])", form)?.focus({ preventScroll: true });
  }

  function reviewRow(name, value, goTo) {
    return [
      h("dt", { text: name }),
      h("dd", { text: value || "Not given" }),
      goTo === null
        ? h("span")
        : h(
            "button",
            {
              type: "button",
              class: "btn-link",
              onclick: () => {
                step = goTo;
                paint();
              },
            },
            "Edit",
          ),
    ];
  }

  paint();
}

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
  button.closest(".form-nav").after(status);
  button.lastChild.textContent = "Submitting…";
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
    button.lastChild.textContent = "Submit report";
    busy(button, false);
    error.textContent = err.message;
    error.hidden = false;
  }
}
