// Report flow: three short steps, photo shrinking in the browser, and inline validation.

import { authEnabled, signInButton, signInGate, signedIn } from "./auth.js";
import { $, h, state, view } from "./core.js";
import { localInput } from "./format.js";
import { validateStep } from "./report-fields.js";
import { detailsStep, itemStep, kindPicker, placeStep, progressSteps } from "./report-steps.js";
import { submit } from "./report-submit.js";

/**
 * The three-step report form.
 * @param {URLSearchParams} params `kind=found` and `item=<id>` prefill it
 */
export async function renderReport(params) {
  const kind = params.get("kind") === "found" ? "found" : "lost";
  if (state.meta.sign_in_required && !signedIn()) {
    return signInGate(
      kind === "found" ? "Sign in to hand in an item" : "Sign in to report a lost item",
      "Reports are linked to your Google account, so you can follow them from any device and nobody else can claim in your name.",
    );
  }
  const fromItem = state.items.find((it) => it.id === params.get("item"));
  /** @type {import("./types.js").Draft} */
  const draft = {
    kind: /** @type {import("./types.js").Kind} */ (kind),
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
    const stepsEl = progressSteps(step);
    const kindSwitch = kindPicker(draft, paint);

    const body = [itemStep, placeStep, detailsStep][step](draft, goTo);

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
        onsubmit: async (/** @type {import("./types.js").UiEvent} */ e) => {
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
      .../** @type {HTMLElement[]} */ (
        [
          h(
            "div",
            { class: "page-head" },
            h(
              "div",
              {},
              h("h1", { text: isFound ? "Report a found item" : "Report a lost item" }),
              h("p", {
                text: signedIn()
                  ? `Filing as ${state.user?.name}. It will appear in My cases on any device.`
                  : "You'll get a tracking code to follow up on this report.",
              }),
            ),
          ),
          signInHint,
          step === 0 ? kindSwitch : null,
          stepsEl,
          h("div", { class: "panel panel-pad" }, form),
        ].filter(Boolean)
      ),
    );
    const slot = $(".signin-slot", root);
    if (slot) signInButton(slot, 220);
    $("textarea, select, input:not([type=radio]):not([type=file])", form)?.focus({ preventScroll: true });
  }

  /** @param {number} n */
  function goTo(n) {
    step = n;
    paint();
  }

  paint();
}
