// Case view: agent progress, matches with explained scores, the ownership check and the handover.

import { signedIn } from "./auth.js?v=19";
import { findCase, saveCase } from "./cases-store.js?v=19";
import { $, ago, api, busy, copy, fmtMs, focusHeading, h, media, pct, ref, stamp, state, toast, view } from "./core.js?v=19";
import { route } from "./router.js?v=19";
import { field } from "./report.js?v=19";

export const STAGES = {
  lost: ["Reported", "Match found", "Ownership verified", "Returned"],
  found: ["Reported", "Possible owner", "Owner verified", "Handed over"],
};

export function stageOf(data) {
  if (data.report.status === "resolved") return 3;
  if (data.matches.some((m) => m.status === "verified" || m.status === "returned")) return 2;
  if (data.matches.length) return 1;
  return 0;
}

export async function renderCase(id, params) {
  const saved = findCase(id) || (signedIn() ? { id, token: "" } : null);
  if (!saved) return renderCodeEntry(id);
  if (!$(".case-page", view)) {
    view.replaceChildren(h("div", { class: "wrap page case-page" },
      h("div", { class: "skeleton", style: "height:64px;margin-bottom:20px" }),
      h("div", { class: "skeleton", style: "height:300px" })));
  }
  let data;
  try {
    data = await api(`/api/reports/${encodeURIComponent(id)}`, { token: saved.token });
  } catch (err) {
    view.replaceChildren(h("div", { class: "narrow page" }, h("div", { class: "panel empty" },
      h("h1", { text: err.status === 404 ? "Case not found" : "Couldn't open this case" }),
      h("p", { text: err.message }),
      h("a", { class: "btn", href: "#/reports" }, "Back to my reports"))));
    return;
  }
  saveCase({ ...saved, title: data.report.attributes.title });
  paintCase(id, saved, data, params?.get?.("new") === "1");
  state.lastSnapshot = snapshot(data);
  clearInterval(state.poll);
  state.poll = setInterval(() => pollCase(id), 15000);
}

export function snapshot(d) {
  return JSON.stringify([d.report.status, d.notifications.length, d.matches.map((m) => [m.id, m.status])]);
}

export async function pollCase(id) {
  const saved = findCase(id) || (signedIn() ? { id, token: "" } : null);
  if (!saved || document.hidden || $("#verify-dialog").open || document.activeElement?.closest("form")) return;
  try {
    const data = await api(`/api/reports/${encodeURIComponent(id)}`, { token: saved.token });
    if (snapshot(data) !== state.lastSnapshot) {
      state.lastSnapshot = snapshot(data);
      paintCase(id, saved, data, false);
      toast("Your case has an update");
    }
  } catch { /* temporary network errors are fine to skip */ }
}

export function paintCase(id, saved, data, isNew) {
  const r = data.report;
  const isLost = r.kind === "lost";
  const stage = stageOf(data);
  const fullCode = `${id}.${saved.token}`;
  const verified = data.matches.find((m) => m.pickup_code);

  const head = h("div", { class: "case-head" },
    media(r, "thumb"),
    h("div", {},
      h("p", { class: "ref", text: `${isLost ? "Lost item" : "Found item"} · ${ref(r.id)}` }),
      h("h1", { text: r.attributes.title }),
      h("p", { class: "meta", text: `${r.zone} · reported ${stamp(r.created_at)} by ${data.contact_name}` })));

  const progress = h("ol", { class: "panel progress", "aria-label": "Case progress" },
    STAGES[r.kind].map((s, i) => h("li", { "data-state": i < stage || stage === 3 ? "done" : i === stage ? "current" : "todo",
      "aria-current": i === stage ? "step" : null }, s)));

  const pickup = verified ? h("section", { class: "pickup", "aria-labelledby": "pickup-title" },
    h("div", {},
      h("h2", { id: "pickup-title", text: "Ready to collect" }),
      h("p", { text: `Go to ${verified.handover_location} and show this code.` })),
    h("code", { text: verified.pickup_code })) : null;

  const newNote = isNew ? h("div", { class: "callout", style: "margin-bottom:20px" },
    h("div", {},
      h("b", { text: "Report submitted. " }),
      "Copy the tracking code on the right if you want to check this from another phone or laptop.")) : null;

  const matchesPanel = h("section", { class: "panel", "aria-labelledby": "matches-title" },
    h("h2", { class: "panel-title", id: "matches-title" },
      isLost ? "Possible matches" : "Possible owners",
      h("span", { class: "muted", text: data.matches.length ? `${data.matches.length} found` : "" })),
    data.matches.length
      ? h("div", {}, data.matches.map((m) => matchRow(m, id, saved, isLost)))
      : h("div", { class: "empty" },
          h("h3", { text: isLost ? "No match yet" : "No owner yet" }),
          h("p", { text: isLost
            ? "Every item handed in from now on is checked against your report. This page refreshes by itself."
            : "When the owner reports it lost, they'll show up here. This page refreshes by itself." })));

  const updates = h("section", { class: "panel", "aria-labelledby": "updates-title" },
    h("h2", { class: "panel-title", id: "updates-title", text: "Updates" }),
    data.notifications.length
      ? h("ul", { class: "updates" }, data.notifications.map((n) => h("li", {}, n.message, h("time", { datetime: n.created_at, text: ago(n.created_at) }))))
      : h("p", { class: "empty", style: "padding:20px", text: "No updates yet." }));

  const activity = h("section", { class: "panel", "aria-labelledby": "activity-title" },
    h("h2", { class: "panel-title", id: "activity-title" }, "Processing log", h("span", { class: "muted", text: `${data.trace.length} steps` })),
    h("ol", { class: "activity" }, data.trace.map((e) =>
      h("li", { class: e.agent === "Coordinator agent" ? "" : "is-ai" },
        h("div", {},
          h("div", { class: "who" }, h("b", { text: e.agent }), e.duration_ms !== null && e.duration_ms !== undefined ? h("span", { class: "ms", text: fmtMs(e.duration_ms) }) : null),
          h("div", { class: "what", text: e.action }),
          e.detail ? h("div", { class: "why", text: e.detail }) : null)))));

  const codePanel = h("section", { class: "panel panel-pad stack", "aria-labelledby": "code-title" },
    h("h2", { id: "code-title", class: "label", text: "Tracking code" }),
    h("div", { class: "code-row" }, h("code", { text: fullCode }), h("button", { class: "btn btn-sm", onclick: () => copy(fullCode) }, "Copy")),
    h("p", { class: "hint", text: "Keep it private. Anyone with it can act on this report." }));

  view.replaceChildren(h("div", { class: "wrap page case-page" },
    h("nav", { class: "crumbs", "aria-label": "Breadcrumb" }, h("a", { href: "#/reports", text: "My reports" }), h("span", { text: "/" }), h("span", { text: "Case" })),
    head, progress, newNote, pickup,
    h("div", { class: "case-grid" },
      h("div", { class: "stack" }, matchesPanel),
      h("div", { class: "case-side" }, codePanel, updates, activity))));
  focusHeading();
}

export const SIGNALS = [["category", "Category"], ["attributes", "Colour & brand"], ["text", "Description"],
  ["semantic", "Meaning (AI)"], ["time", "Timing"], ["location", "Distance"]];
export const VERDICT = { same: ["Same item", "badge-green"], possibly_same: ["Possibly the same", "badge-amber"], different: ["Different item", "badge-red"] };

export function matchRow(m, id, saved, isLost) {
  const c = m.counterpart;
  const actions = [];
  if (isLost && (m.status === "proposed" || m.status === "verifying")) {
    actions.push(h("button", { class: "btn btn-primary", onclick: (e) => startClaim(m, id, saved, e.currentTarget) }, "This is mine"),
      h("span", { class: "hint", text: `${m.attempts_left} ${m.attempts_left === 1 ? "attempt" : "attempts"} left` }));
  } else if (!isLost && m.status === "verified") {
    const input = h("input", { id: `code-${m.id}`, required: true, minlength: "6", maxlength: "6", autocomplete: "off", placeholder: "ABC123" });
    actions.push(h("form", { class: "handover", onsubmit: async (e) => {
      e.preventDefault();
      const btn = e.currentTarget.querySelector("button");
      busy(btn, true);
      try {
        await api(`/api/matches/${encodeURIComponent(m.id)}/handover`, { method: "POST", token: saved.token, json: { pickup_code: input.value.trim() } });
        toast("Handover confirmed. Thank you!");
        renderCase(id);
      } catch (err) { toast(err.message); busy(btn, false); }
    } }, h("div", { class: "field" }, h("label", { for: input.id, text: "Owner's pickup code" }), input),
      h("button", { class: "btn btn-primary" }, h("span", { class: "spinner", "aria-hidden": "true" }), h("span", { text: "Confirm handover" }))));
  } else if (!isLost && (m.status === "proposed" || m.status === "verifying")) {
    actions.push(h("span", { class: "hint", text: "Waiting for the owner to verify." }));
  }
  const statusBadge = { verified: ["Verified", "badge-green"], returned: ["Returned", "badge-green"], locked: ["Locked", "badge-red"], verifying: ["Verifying", "badge-amber"] }[m.status];

  return h("article", { class: "match" },
    media(c, "thumb"),
    h("div", {},
      h("div", { class: "match-top" },
        h("div", {},
          h("h3", { text: c.attributes.title }),
          h("p", { class: "meta", text: `${c.kind === "found" ? "Found" : "Lost"} at ${c.zone} · ${ago(c.occurred_at)}` }),
          statusBadge ? h("span", { class: `badge ${statusBadge[1]}`, style: "margin-top:6px", text: statusBadge[0] }) : null),
        h("div", { class: "score" }, h("b", { text: `${pct(m.score)}%` }), h("span", { text: "match" }))),
      m.reasons.length ? h("ul", { class: "reasons", "aria-label": "Why it matched" }, m.reasons.map((r) => h("li", { text: r }))) : null,
      m.detective ? h("div", { class: "note" },
        h("div", { class: "note-head" }, "Second check",
          h("span", { class: `badge ${VERDICT[m.detective.verdict][1]}`, text: `${VERDICT[m.detective.verdict][0]} · ${pct(m.detective.confidence)}%` })),
        h("p", { text: m.detective.rationale })) : null,
      h("details", { class: "details" },
        h("summary", { text: "How the score was worked out" }),
        h("div", { class: "bars" }, SIGNALS.filter(([k]) => m.breakdown[k] !== null && m.breakdown[k] !== undefined).map(([k, name]) => [
          h("span", { text: name }),
          h("span", { class: "bar", role: "img", "aria-label": `${name}: ${pct(m.breakdown[k])}%` }, h("i", { style: `width:${pct(m.breakdown[k])}%` })),
          h("span", { class: "v", text: `${pct(m.breakdown[k])}%` })]))),
      m.status === "locked" ? h("p", { class: "hint", style: "margin-top:10px", text: "Locked after 3 unsuccessful attempts. Contact the help desk if this is yours." }) : null,
      actions.length ? h("div", { class: "match-actions" }, actions) : null));
}


export async function startClaim(m, id, saved, button) {
  busy(button, true);
  try {
    const { questions } = await api(`/api/matches/${encodeURIComponent(m.id)}/claim`, { method: "POST", token: saved.token });
    state.claim = { m, id, saved, questions };
    $("#attempts-left").textContent = `${m.attempts_left} ${m.attempts_left === 1 ? "attempt" : "attempts"} left.`;
    $("#verify-error").hidden = true;
    $("#questions").replaceChildren(...questions.map((q, i) =>
      h("div", { class: "field" }, h("label", { for: `answer-${i}`, text: q }), h("textarea", { id: `answer-${i}`, rows: "2", maxlength: "300", required: true }))));
    $("#verify-dialog").showModal();
  } catch (err) { toast(err.message); } finally { busy(button, false); }
}

export async function submitAnswers(e) {
  e.preventDefault();
  const claim = state.claim;
  if (!claim) return;
  const answers = claim.questions.map((_, i) => $(`#answer-${i}`).value.trim());
  const error = $("#verify-error");
  if (answers.some((a) => !a)) { error.textContent = "Please answer both questions."; error.hidden = false; return; }
  const button = $("#verify-submit");
  busy(button, true);
  try {
    const res = await api(`/api/matches/${encodeURIComponent(claim.m.id)}/verify`, { method: "POST", token: claim.saved.token, json: { answers } });
    if (res.passed) {
      $("#verify-dialog").close();
      toast("Verified. Your pickup code is ready.");
      await renderCase(claim.id);
    } else {
      $("#attempts-left").textContent = `${res.attempts_left} ${res.attempts_left === 1 ? "attempt" : "attempts"} left.`;
      error.textContent = res.attempts_left ? res.feedback : "Too many unsuccessful attempts. This claim is now locked.";
      error.hidden = false;
      if (!res.attempts_left) setTimeout(() => { $("#verify-dialog").close(); renderCase(claim.id); }, 1800);
    }
  } catch (err) {
    error.textContent = err.message;
    error.hidden = false;
  } finally { busy(button, false); }
}

export function renderCodeEntry(id) {
  const input = h("input", { id: "code", required: true, autocomplete: "off", spellcheck: "false", placeholder: id ? "Paste your tracking code" : "rep_xxxx.xxxxxxxx" });
  view.replaceChildren(h("div", { class: "narrow page" },
    h("div", { class: "page-head" }, h("div", {}, h("h1", { text: "Open a case" }), h("p", { text: "Enter the tracking code you got when you filed the report." }))),
    h("form", { class: "panel panel-pad stack", onsubmit: (e) => { e.preventDefault(); openWithCode(input.value, id); } },
      field("code", "Tracking code", input, null, true),
      h("div", {}, h("button", { class: "btn btn-primary" }, "Open case")))));
  focusHeading();
}

export function openWithCode(raw, expectedId) {
  const value = raw.trim();
  const [id, token] = value.includes(".") ? value.split(".") : [expectedId, value];
  if (!id || !token) { toast("That doesn't look like a tracking code."); return; }
  saveCase({ id, token, kind: "", title: "Case", created: new Date().toISOString() });
  if (location.hash === `#/case/${id}`) route(); else location.hash = `#/case/${id}`;
}
