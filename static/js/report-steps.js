// The three steps of the report form, the progress bar and the lost/found switch.

import { h, state, svg } from "./core.js";
import { localInput } from "./format.js";
import { field, photoPicker } from "./report-fields.js";

/** @typedef {import("./types.js").Draft} Draft */

export const STEPS = ["Item", "Where & when", "Your details"];

/**
 * The step indicator above the form.
 * @param {number} step the current step, from 0
 */
export function progressSteps(step) {
  return h(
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
}

/**
 * The "I lost / I found something" switch.
 * @param {Draft} draft
 * @param {() => void} onChange called after the kind changes
 */
export function kindPicker(draft, onChange) {
  return h(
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
            draft.kind = /** @type {import("./types.js").Kind} */ (v);
            history.replaceState(null, "", `#/report?kind=${v}`);
            onChange();
          },
        }),
        h("label", { for: `kind-${v}`, text: t }),
      ),
    ),
  );
}

/**
 * Step 1: the photo and the description.
 * @param {Draft} draft
 */
export function itemStep(draft) {
  const isFound = draft.kind === "found";
  return h(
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
          oninput: (/** @type {import("./types.js").UiEvent} */ e) => {
            draft.description = e.target.value;
          },
        },
        draft.description,
      ),
      "Colour, brand, size, stickers, scratches. English, Telugu, Hindi and Tamil all work.",
      true,
    ),
  );
}

/**
 * Step 2: where and when.
 * @param {Draft} draft
 */
export function placeStep(draft) {
  const isFound = draft.kind === "found";
  return h(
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
            onchange: (/** @type {import("./types.js").UiEvent} */ e) => {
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
          oninput: (/** @type {import("./types.js").UiEvent} */ e) => {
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
        oninput: (/** @type {import("./types.js").UiEvent} */ e) => {
          draft.spot = e.target.value;
        },
      }),
      isFound ? "Only shared with the owner after they're verified." : null,
    ),
  );
}

/**
 * Step 3: contact name, the finder's hidden detail, and a review of everything entered.
 * @param {Draft} draft
 * @param {(step: number) => void} goTo jump back to a step to edit it
 */
export function detailsStep(draft, goTo) {
  const isFound = draft.kind === "found";
  return h(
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
        oninput: (/** @type {import("./types.js").UiEvent} */ e) => {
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
              oninput: (/** @type {import("./types.js").UiEvent} */ e) => {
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
      reviewRow("Photo", draft.file ? draft.file.name : "None", () => goTo(0)),
      reviewRow("Description", draft.description, () => goTo(0)),
      reviewRow("Location", [draft.zone, draft.spot].filter(Boolean).join(" · "), () => goTo(1)),
      reviewRow(
        isFound ? "Found on" : "Lost on",
        new Date(draft.when).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }),
        () => goTo(1),
      ),
    ),
  );
}

/**
 * One reviewed answer with an Edit link.
 * @param {string} name
 * @param {string} value
 * @param {(() => void) | null} onEdit null when the answer can't be edited here
 */
function reviewRow(name, value, onEdit) {
  return [
    h("dt", { text: name }),
    h("dd", { text: value || "Not given" }),
    onEdit ? h("button", { type: "button", class: "btn-link", onclick: onEdit }, "Edit") : h("span"),
  ];
}
