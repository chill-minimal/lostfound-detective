// Case view, match card: explained scores, the detective's verdict, and the ownership check.

import { renderCase } from "./case.js?v=20";
import { $, api, busy, h, media, state, toast } from "./core.js?v=20";
import { ago, pct } from "./format.js?v=20";

export const SIGNALS = [
  ["category", "Category"],
  ["attributes", "Colour & brand"],
  ["text", "Description"],
  ["semantic", "Meaning (AI)"],
  ["time", "Timing"],
  ["location", "Distance"],
];
export const VERDICT = {
  same: ["Same item", "badge-green"],
  possibly_same: ["Possibly the same", "badge-amber"],
  different: ["Different item", "badge-red"],
};

export function matchRow(m, id, saved, isLost) {
  const c = m.counterpart;
  const actions = [];
  if (isLost && (m.status === "proposed" || m.status === "verifying")) {
    actions.push(
      h(
        "button",
        { class: "btn btn-primary", onclick: (e) => startClaim(m, id, saved, e.currentTarget) },
        "This is mine",
      ),
      h("span", { class: "hint", text: `${m.attempts_left} ${m.attempts_left === 1 ? "attempt" : "attempts"} left` }),
    );
  } else if (!isLost && m.status === "verified") {
    const input = h("input", {
      id: `code-${m.id}`,
      required: true,
      minlength: "6",
      maxlength: "6",
      autocomplete: "off",
      placeholder: "ABC123",
    });
    actions.push(
      h(
        "form",
        {
          class: "handover",
          onsubmit: async (e) => {
            e.preventDefault();
            const btn = e.currentTarget.querySelector("button");
            busy(btn, true);
            try {
              await api(`/api/matches/${encodeURIComponent(m.id)}/handover`, {
                method: "POST",
                token: saved.token,
                json: { pickup_code: input.value.trim() },
              });
              toast("Handover confirmed. Thank you!");
              renderCase(id);
            } catch (err) {
              toast(err.message);
              busy(btn, false);
            }
          },
        },
        h("div", { class: "field" }, h("label", { for: input.id, text: "Owner's pickup code" }), input),
        h(
          "button",
          { class: "btn btn-primary" },
          h("span", { class: "spinner", "aria-hidden": "true" }),
          h("span", { text: "Confirm handover" }),
        ),
      ),
    );
  } else if (!isLost && (m.status === "proposed" || m.status === "verifying")) {
    actions.push(h("span", { class: "hint", text: "Waiting for the owner to verify." }));
  }
  const statusBadge = {
    verified: ["Verified", "badge-green"],
    returned: ["Returned", "badge-green"],
    locked: ["Locked", "badge-red"],
    verifying: ["Verifying", "badge-amber"],
  }[m.status];

  return h(
    "article",
    { class: "match" },
    media(c, "thumb"),
    h(
      "div",
      {},
      h(
        "div",
        { class: "match-top" },
        h(
          "div",
          {},
          h("h3", { text: c.attributes.title }),
          h("p", {
            class: "meta",
            text: `${c.kind === "found" ? "Found" : "Lost"} at ${c.zone} · ${ago(c.occurred_at)}`,
          }),
          statusBadge
            ? h("span", { class: `badge ${statusBadge[1]}`, style: "margin-top:6px", text: statusBadge[0] })
            : null,
        ),
        h("div", { class: "score" }, h("b", { text: `${pct(m.score)}%` }), h("span", { text: "match" })),
      ),
      m.reasons.length
        ? h(
            "ul",
            { class: "reasons", "aria-label": "Why it matched" },
            m.reasons.map((r) => h("li", { text: r })),
          )
        : null,
      m.detective
        ? h(
            "div",
            { class: "note" },
            h(
              "div",
              { class: "note-head" },
              "Second check",
              h("span", {
                class: `badge ${VERDICT[m.detective.verdict][1]}`,
                text: `${VERDICT[m.detective.verdict][0]} · ${pct(m.detective.confidence)}%`,
              }),
            ),
            h("p", { text: m.detective.rationale }),
          )
        : null,
      h(
        "details",
        { class: "details" },
        h("summary", { text: "How the score was worked out" }),
        h(
          "div",
          { class: "bars" },
          SIGNALS.filter(([k]) => m.breakdown[k] !== null && m.breakdown[k] !== undefined).map(([k, name]) => [
            h("span", { text: name }),
            h(
              "span",
              { class: "bar", role: "img", "aria-label": `${name}: ${pct(m.breakdown[k])}%` },
              h("i", { style: `width:${pct(m.breakdown[k])}%` }),
            ),
            h("span", { class: "v", text: `${pct(m.breakdown[k])}%` }),
          ]),
        ),
      ),
      m.status === "locked"
        ? h("p", {
            class: "hint",
            style: "margin-top:10px",
            text: "Locked after 3 unsuccessful attempts. Contact the help desk if this is yours.",
          })
        : null,
      actions.length ? h("div", { class: "match-actions" }, actions) : null,
    ),
  );
}

export async function startClaim(m, id, saved, button) {
  busy(button, true);
  try {
    const { questions } = await api(`/api/matches/${encodeURIComponent(m.id)}/claim`, {
      method: "POST",
      token: saved.token,
    });
    state.claim = { m, id, saved, questions };
    $("#attempts-left").textContent = `${m.attempts_left} ${m.attempts_left === 1 ? "attempt" : "attempts"} left.`;
    $("#verify-error").hidden = true;
    $("#questions").replaceChildren(
      ...questions.map((q, i) =>
        h(
          "div",
          { class: "field" },
          h("label", { for: `answer-${i}`, text: q }),
          h("textarea", { id: `answer-${i}`, rows: "2", maxlength: "300", required: true }),
        ),
      ),
    );
    $("#verify-dialog").showModal();
  } catch (err) {
    toast(err.message);
  } finally {
    busy(button, false);
  }
}

export async function submitAnswers(e) {
  e.preventDefault();
  const claim = state.claim;
  if (!claim) return;
  const answers = claim.questions.map((_, i) => $(`#answer-${i}`).value.trim());
  const error = $("#verify-error");
  if (answers.some((a) => !a)) {
    error.textContent = "Please answer both questions.";
    error.hidden = false;
    return;
  }
  const button = $("#verify-submit");
  busy(button, true);
  try {
    const res = await api(`/api/matches/${encodeURIComponent(claim.m.id)}/verify`, {
      method: "POST",
      token: claim.saved.token,
      json: { answers },
    });
    if (res.passed) {
      $("#verify-dialog").close();
      toast("Verified. Your pickup code is ready.");
      await renderCase(claim.id);
    } else {
      $("#attempts-left").textContent =
        `${res.attempts_left} ${res.attempts_left === 1 ? "attempt" : "attempts"} left.`;
      error.textContent = res.attempts_left
        ? res.feedback
        : "Too many unsuccessful attempts. This claim is now locked.";
      error.hidden = false;
      if (!res.attempts_left)
        setTimeout(() => {
          $("#verify-dialog").close();
          renderCase(claim.id);
        }, 1800);
    }
  } catch (err) {
    error.textContent = err.message;
    error.hidden = false;
  } finally {
    busy(button, false);
  }
}
