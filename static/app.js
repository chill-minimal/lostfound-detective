// Lost & Found Detective — web client. No framework, no innerHTML with user data.
const $ = (sel, root = document) => root.querySelector(sel);
const STORAGE_KEY = "lfd.reports";
const state = { kind: "lost", zones: [], categories: [], activeClaim: null };

/** Tiny DOM builder: text is always set via textContent, so it is XSS-safe. */
function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value === null || value === undefined || value === false) continue;
    if (key === "class") el.className = value;
    else if (key === "text") el.textContent = value;
    else if (key.startsWith("on")) el.addEventListener(key.slice(2), value);
    else if (key === "style") el.style.cssText = value;
    else el.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children.flat()) {
    if (child === null || child === undefined || child === false) continue;
    el.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return el;
}

async function api(path, { method = "GET", body, code, json } = {}) {
  const headers = {};
  if (code) headers["X-Tracking-Code"] = code.includes(".") ? code.split(".")[1] : code;
  let payload = body;
  if (json !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(json);
  }
  let res;
  try {
    res = await fetch(path, { method, headers, body: payload, signal: AbortSignal.timeout(60000) });
  } catch (err) {
    throw new Error(err.name === "TimeoutError"
      ? "The agents are taking longer than usual. Please try again in a moment."
      : "Network problem. Check your connection and try again.");
  }
  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(errorText(data) || `Request failed (${res.status})`);
  return data;
}

function errorText(data) {
  if (typeof data.detail === "string") return data.detail;
  if (Array.isArray(data.detail) && data.detail.length) {
    const first = data.detail[0];
    const field = Array.isArray(first.loc) ? first.loc[first.loc.length - 1] : "";
    return `${field ? field.replace(/_/g, " ") + ": " : ""}${first.msg}`;
  }
  return "";
}

const label = (s) => s.replace(/_/g, " ");
const pct = (score) => Math.round(score * 100);

function timeAgo(iso) {
  const mins = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins} min ago`;
  const hours = Math.round(mins / 60);
  if (hours < 24) return `${hours} h ago`;
  return `${Math.round(hours / 24)} d ago`;
}

function toast(message) {
  const el = $("#toast");
  el.textContent = message;
  el.hidden = false;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => { el.hidden = true; }, 3200);
}

function setBusy(button, busy) {
  button.disabled = busy;
  button.classList.toggle("is-busy", busy);
  button.setAttribute("aria-busy", String(busy));
}

const ICONS = {
  electronics: "M4 5h16v11H4z M2 19h20",
  id_card: "M3 6h18v12H3z M6 10h5 M6 14h7 M15 10h3v4h-3z",
  wallet: "M3 7h15a3 3 0 0 1 3 3v8H3z M3 7l12-3v3 M16 13h2",
  keys: "M12 12a4 4 0 1 1-8 0a4 4 0 1 1 8 0z M12 12h9 M18 12v3 M15 12v2",
  bag: "M5 8h14l-1 12H6z M9 8V6a3 3 0 0 1 6 0v2",
  books: "M4 5h6a2 2 0 0 1 2 2v13a2 2 0 0 0-2-2H4z M20 5h-6a2 2 0 0 0-2 2v13a2 2 0 0 1 2-2h6z",
  clothing: "M8 4 3 7l2 4 3-1v10h8V10l3 1 2-4-5-3a4 4 0 0 1-8 0z",
  accessories: "M3 13a3 3 0 1 0 6 0a3 3 0 1 0-6 0z M15 13a3 3 0 1 0 6 0a3 3 0 1 0-6 0z M9 13h6",
  bottle: "M10 2h4v3l2 3v13H8V8l2-3z M8 12h8",
  other: "M4 8l8-4 8 4v8l-8 4-8-4z M4 8l8 4 8-4 M12 12v8",
};

function icon(category) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS(ns, "path");
  path.setAttribute("d", ICONS[category] || ICONS.other);
  svg.append(path);
  return svg;
}

function thumb(report) {
  return h("div", { class: `thumb cat-${report.attributes.category}` },
    report.has_image
      ? h("img", { src: `/api/reports/${encodeURIComponent(report.id)}/image`, alt: report.attributes.title, loading: "lazy" })
      : h("span", { class: "thumb-icon" }, icon(report.attributes.category),
          h("span", { class: "thumb-label", text: label(report.attributes.category) })));
}

function ring(score) {
  return h("div", { class: "ring", style: `--p:${pct(score)}`, role: "img", "aria-label": `${pct(score)} percent match` },
    h("span", { text: `${pct(score)}%` }));
}

// ------------------------------------------------------------------ storage
function savedReports() {
  try { return JSON.parse(localStorage.getItem(STORAGE_KEY) || "[]"); } catch { return []; }
}
function saveReport(entry) {
  const list = savedReports().filter((r) => r.code !== entry.code);
  list.unshift(entry);
  localStorage.setItem(STORAGE_KEY, JSON.stringify(list.slice(0, 8)));
  renderSaved();
}
function renderSaved() {
  const list = savedReports();
  $("#my-reports").hidden = list.length === 0;
  $("#my-reports-list").replaceChildren(...list.map((r) =>
    h("li", {}, h("button", { type: "button", onclick: () => openCase(r.code) }, `${r.kind === "found" ? "Found" : "Lost"}: ${r.title}`))));
}

// -------------------------------------------------------------- report form
function setKind(kind, focus = false) {
  state.kind = kind;
  const form = $("#report-form");
  form.elements.kind.value = kind;
  for (const tab of document.querySelectorAll('[role="tab"]')) {
    const selected = tab.dataset.kind === kind;
    tab.setAttribute("aria-selected", String(selected));
    tab.tabIndex = selected ? 0 : -1;
    if (selected) { form.setAttribute("aria-labelledby", tab.id); if (focus) tab.focus(); }
  }
  const found = kind === "found";
  $(".found-only").hidden = !found;
  $("#private_details").required = found;
  $("[data-when-label]").textContent = found ? "When did you find it?" : "When did you lose it?";
  $("[data-detail-label]").textContent = found ? "Where is it now?" : "Exact spot";
  $("#location_detail").placeholder = found ? "e.g. Handed to library front desk" : "e.g. 2nd floor reading hall";
  $("#description").placeholder = found ? "e.g. Blue steel water bottle found under a bench" : "e.g. Black HP laptop charger with a braided cable";
}

function initTabs() {
  const tabs = [...document.querySelectorAll('[role="tab"]')];
  tabs.forEach((tab, i) => {
    tab.addEventListener("click", () => setKind(tab.dataset.kind));
    tab.addEventListener("keydown", (e) => {
      if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
      e.preventDefault();
      const next = tabs[(i + (e.key === "ArrowRight" ? 1 : tabs.length - 1)) % tabs.length];
      setKind(next.dataset.kind, true);
    });
  });
  for (const link of document.querySelectorAll("[data-kind-link]")) {
    link.addEventListener("click", () => setKind(link.dataset.kindLink));
  }
}

function localNow() {
  const d = new Date();
  d.setMinutes(d.getMinutes() - d.getTimezoneOffset());
  return d.toISOString().slice(0, 16);
}

function initPhoto() {
  const input = $("#photo");
  const preview = $("#photo-preview");
  const zone = input.closest(".dropzone");
  const clear = $("#photo-clear");
  const show = () => {
    const file = input.files[0];
    if (preview.src) URL.revokeObjectURL(preview.src);
    if (!file) { preview.hidden = true; preview.removeAttribute("src"); clear.hidden = true; return; }
    preview.src = URL.createObjectURL(file);
    preview.alt = `Selected photo: ${file.name}`;
    preview.hidden = false;
    clear.hidden = false;
  };
  input.addEventListener("change", show);
  clear.addEventListener("click", () => { input.value = ""; show(); input.focus(); });
  ["dragenter", "dragover"].forEach((t) => zone.addEventListener(t, () => zone.classList.add("is-drag")));
  ["dragleave", "drop"].forEach((t) => zone.addEventListener(t, () => zone.classList.remove("is-drag")));
}

function validate(form) {
  const problems = [];
  for (const el of form.querySelectorAll("input, select, textarea")) {
    if (el.type === "hidden" || el.type === "file" || el.closest("[hidden]")) continue;
    const ok = el.checkValidity();
    el.setAttribute("aria-invalid", String(!ok));
    if (!ok) problems.push(el);
  }
  const secret = form.elements.private_details;
  if (state.kind === "found" && secret.value.trim().length < 8) {
    secret.setAttribute("aria-invalid", "true");
    if (!problems.includes(secret)) problems.push(secret);
  }
  const file = form.elements.image.files[0];
  if (file && file.size > 5 * 1024 * 1024) problems.push(form.elements.image);
  return problems;
}

async function submitReport(event) {
  event.preventDefault();
  const form = event.currentTarget;
  const error = $("#form-error");
  error.hidden = true;
  const problems = validate(form);
  if (problems.length) {
    const first = problems[0];
    const name = first.labels?.[0]?.textContent.replace("*", "").replace(/\s*\(.*\)/, "").trim() || "this field";
    error.textContent = first.type === "file" ? "The photo must be under 5 MB." : `Please complete “${name}”.`;
    error.hidden = false;
    first.focus();
    return;
  }
  const data = new FormData(form);
  data.set("occurred_at", new Date(form.elements.occurred_at.value).toISOString());
  if (!form.elements.image.files[0]) data.delete("image");
  if (state.kind === "lost") data.delete("private_details");

  const button = $("#submit-btn");
  setBusy(button, true);
  $("#result").replaceChildren(pendingPanel(Boolean(form.elements.image.files[0])));
  try {
    const result = await api("/api/reports", { method: "POST", body: data });
    const code = `${result.report.id}.${result.tracking_code}`;
    saveReport({ code, kind: result.report.kind, title: result.report.attributes.title });
    renderResult(result, code);
    form.reset();
    form.elements.occurred_at.value = localNow();
    $("#photo").dispatchEvent(new Event("change"));
    setKind(state.kind);
    refreshAll();
  } catch (err) {
    $("#result").replaceChildren();
    error.textContent = err.message;
    error.hidden = false;
  } finally {
    setBusy(button, false);
  }
}

function pendingPanel(hasPhoto) {
  const steps = [
    ["Intake agent", hasPhoto ? "Reading your photo and description…" : "Reading your description…"],
    ["Matcher agent", "Comparing with every open report…"],
    ["Notifier agent", "Getting ready to alert both sides…"],
  ];
  return h("div", { class: "card panel", "aria-busy": "true" },
    h("div", { class: "panel-head" }, h("h3", { text: "Agents at work" })),
    h("ol", { class: "pending" }, steps.map(([agent, text], i) =>
      h("li", { style: `animation-delay:${i * 1.2}s` },
        h("span", { class: "dot", "aria-hidden": "true" }),
        h("span", {}, h("strong", { text: agent }), " ", text)))));
}

function formatMs(ms) {
  return ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`;
}

const SIGNALS = [
  ["category", "Category"],
  ["attributes", "Colour & brand"],
  ["text", "Description"],
  ["semantic", "Meaning (AI)"],
  ["time", "Timing"],
  ["location", "Distance"],
];

function breakdown(m) {
  const rows = SIGNALS.filter(([key]) => m.breakdown[key] !== null && m.breakdown[key] !== undefined);
  return h("details", { class: "why" },
    h("summary", { text: "Why this score?" }),
    h("div", { class: "bars" }, rows.flatMap(([key, name]) => [
      h("span", { text: name }),
      h("span", { class: "bar", role: "img", "aria-label": `${name} ${pct(m.breakdown[key])} percent` },
        h("span", { style: `width:${pct(m.breakdown[key])}%` })),
      h("span", { class: "v", text: `${pct(m.breakdown[key])}%` }),
    ])));
}

const VERDICTS = { same: "Same item", possibly_same: "Possibly", different: "Different" };

function detectiveNote(note) {
  if (!note) return null;
  return h("div", { class: "detective" },
    h("strong", {}, "Detective's note",
      h("span", { class: `verdict verdict-${note.verdict}`, text: `${VERDICTS[note.verdict]} · ${pct(note.confidence)}%` })),
    h("p", { text: note.rationale }),
    note.compared_photos ? h("p", { class: "muted", text: "Checked the photo evidence." }) : null);
}

function renderTimeline(trace) {
  return h("ol", { class: "timeline" }, trace.map((e, i) =>
    h("li", { style: `animation-delay:${i * 140}ms` },
      h("div", { class: "t-agent" }, e.agent,
        e.duration_ms != null ? h("span", { class: "t-time", text: formatMs(e.duration_ms) }) : null),
      h("div", { class: "t-action", text: e.action }),
      e.detail ? h("div", { class: "t-detail", text: e.detail }) : null)));
}

function codeBox(code) {
  return h("div", { class: "code-box" },
    h("code", { text: code }),
    h("button", { type: "button", class: "btn", onclick: async () => {
      try { await navigator.clipboard.writeText(code); toast("Tracking code copied"); }
      catch { toast("Select the code and copy it manually"); }
    } }, "Copy"));
}

function renderResult(result, code) {
  const isLost = result.report.kind === "lost";
  const container = $("#result");
  container.replaceChildren(
    h("div", { class: "card panel" },
      h("div", { class: "panel-head" },
        h("h3", { text: `Case opened: ${result.report.attributes.title}` }),
        h("span", { class: "status-pill", text: label(result.report.attributes.category) })),
      h("p", { class: "muted", text: "Your private tracking code. It's saved on this device; keep a copy to check from elsewhere." }),
      codeBox(code),
      h("div", { class: "callout" }, "Anyone with this code can manage the case, so don't post it publicly.")),
    h("div", { class: "card panel" },
      h("div", { class: "panel-head" }, h("h3", { text: "What the agents did" })),
      renderTimeline(result.trace)),
    h("div", { class: "card panel" },
      h("div", { class: "panel-head" }, h("h3", { text: result.matches.length ? "Possible matches" : "No match yet" })),
      renderMatches(result.matches, { code, isLost })));
  container.focus({ preventScroll: false });
  container.scrollIntoView({ behavior: "smooth", block: "start" });
}

function renderMatches(matches, ctx) {
  if (!matches.length) {
    return h("p", { class: "empty", text: ctx.isLost
      ? "Nothing matches yet. The Matcher agent re-checks every time a new item is handed in, and you'll see it here."
      : "No one has reported this as lost yet. We'll notify the owner as soon as they do." });
  }
  return h("ul", { class: "matches" }, matches.map((m) => {
    const c = m.counterpart;
    const actions = [h("span", { class: `status-pill status-${m.status}`, text: m.status })];
    if (ctx.isLost && (m.status === "proposed" || m.status === "verifying")) {
      actions.push(h("button", { type: "button", class: "btn btn-accent", onclick: (e) => startClaim(m, ctx.code, e.currentTarget) }, "This is mine"));
    }
    if (!ctx.isLost && m.status === "verified") actions.push(handoverForm(m, ctx.code));
    return h("li", { class: "match" },
      thumb(c),
      h("div", {},
        h("h4", { text: c.attributes.title }),
        h("p", { class: "match-meta", text: `${c.kind === "found" ? "Found" : "Lost"} at ${c.zone} · ${timeAgo(c.occurred_at)}` }),
        h("ul", { class: "chips", "aria-label": "Why it matched" }, m.reasons.map((r) => h("li", { class: "chip chip-ok", text: r }))),
        detectiveNote(m.detective),
        breakdown(m)),
      h("div", { class: "match-actions" }, ring(m.score), ...actions));
  }));
}

function handoverForm(match, code) {
  const input = h("input", { id: `pickup-${match.id}`, maxlength: "6", required: true, autocomplete: "off", placeholder: "ABC123" });
  return h("form", { class: "inline-form", onsubmit: async (e) => {
    e.preventDefault();
    const button = e.currentTarget.querySelector("button");
    setBusy(button, true);
    try {
      await api(`/api/matches/${encodeURIComponent(match.id)}/handover`, { method: "POST", code, json: { pickup_code: input.value.trim() } });
      toast("Handover confirmed. Thank you!");
      await openCase(code);
      refreshAll();
    } catch (err) { toast(err.message); } finally { setBusy(button, false); }
  } },
    h("div", { class: "field" }, h("label", { for: input.id, text: "Owner's pickup code" }), input),
    h("button", { class: "btn btn-primary", type: "submit" }, h("span", { class: "btn-label", text: "Confirm handover" }), h("span", { class: "spinner", "aria-hidden": "true" })));
}

// ---------------------------------------------------------- verification
async function startClaim(match, code, button) {
  setBusy(button, true);
  try {
    const { questions } = await api(`/api/matches/${encodeURIComponent(match.id)}/claim`, { method: "POST", code });
    state.activeClaim = { match, code, questions };
    $("#attempts-left").textContent = String(match.attempts_left);
    $("#verify-error").hidden = true;
    $("#questions").replaceChildren(...questions.map((q, i) =>
      h("div", { class: "field" },
        h("label", { for: `answer-${i}`, text: q }),
        h("textarea", { id: `answer-${i}`, rows: "2", maxlength: "300", required: true }))));
    $("#verify-dialog").showModal();
    $("#answer-0")?.focus();
  } catch (err) { toast(err.message); } finally { setBusy(button, false); }
}

async function submitAnswers(event) {
  event.preventDefault();
  const claim = state.activeClaim;
  if (!claim) return;
  const answers = claim.questions.map((_, i) => $(`#answer-${i}`).value.trim());
  const error = $("#verify-error");
  if (answers.some((a) => a.length === 0)) {
    error.textContent = "Please answer every question.";
    error.hidden = false;
    return;
  }
  const button = $("#verify-submit");
  setBusy(button, true);
  try {
    const result = await api(`/api/matches/${encodeURIComponent(claim.match.id)}/verify`, { method: "POST", code: claim.code, json: { answers } });
    if (result.passed) {
      $("#verify-dialog").close();
      await openCase(claim.code);
      showPickup(result, $("#case"));
      refreshAll();
    } else {
      $("#attempts-left").textContent = String(result.attempts_left);
      error.textContent = `${result.feedback} ${result.attempts_left ? `${result.attempts_left} attempt(s) left.` : ""}`;
      error.hidden = false;
      if (!result.attempts_left) setTimeout(() => { $("#verify-dialog").close(); openCase(claim.code); }, 1600);
    }
  } catch (err) {
    error.textContent = err.message;
    error.hidden = false;
  } finally { setBusy(button, false); }
}

function showPickup(result, target) {
  const panel = h("div", { class: "card panel" },
    h("div", { class: "pickup" },
      h("h3", { text: "Ownership verified" }),
      h("p", { text: `Collect it at ${result.handover_zone}${result.handover_detail ? ` (${result.handover_detail})` : ""}. Show this code:` }),
      h("code", { text: result.pickup_code }),
      h("p", { class: "muted", text: `Verifier confidence ${pct(result.confidence)}%` })));
  target.prepend(panel);
  panel.scrollIntoView({ behavior: "smooth", block: "center" });
  toast("Verified! Your pickup code is ready.");
}

// ---------------------------------------------------------------- tracking
async function openCase(rawCode) {
  const code = rawCode.trim();
  const container = $("#case");
  const [id, token] = code.trim().split(".");
  if (!id || !token) { toast("That doesn't look like a tracking code."); return; }
  $("#tracking").value = code;
  container.replaceChildren(h("div", { class: "skeleton", style: "min-height:160px" }));
  try {
    const data = await api(`/api/reports/${encodeURIComponent(id)}`, { code });
    state.caseCode = code;
    state.caseSnapshot = snapshot(data);
    const isLost = data.report.kind === "lost";
    const verified = data.matches.find((m) => m.status === "verified" || m.status === "returned");
    container.replaceChildren(
      h("div", { class: "card panel" },
        h("div", { class: "panel-head" },
          h("h3", { text: data.report.attributes.title }),
          h("span", { class: "live", text: "Live" }),
          h("span", { class: `status-pill status-${data.report.status === "resolved" ? "returned" : "proposed"}`, text: data.report.status })),
        h("p", { class: "muted", text: `${isLost ? "Lost" : "Found"} at ${data.report.zone} · reported ${timeAgo(data.report.created_at)} by ${data.contact_name}` }),
        verified && !isLost && verified.status === "verified"
          ? h("div", { class: "callout callout-ok" }, "The owner has been verified. Ask for their pickup code and confirm the handover below.")
          : null),
      h("div", { class: "card panel" },
        h("div", { class: "panel-head" }, h("h3", { text: "Matches" })),
        renderMatches(data.matches, { code, isLost })),
      h("div", { class: "card panel" },
        h("div", { class: "panel-head" }, h("h3", { text: "Notifications" })),
        data.notifications.length
          ? h("ul", { class: "notes" }, data.notifications.map((n) => h("li", {}, n.message, h("time", { datetime: n.created_at, text: timeAgo(n.created_at) }))))
          : h("p", { class: "muted", text: "No notifications yet." })),
      h("div", { class: "card panel" },
        h("div", { class: "panel-head" }, h("h3", { text: "Agent timeline" })),
        renderTimeline(data.trace)));
    container.focus({ preventScroll: true });
  } catch (err) {
    container.replaceChildren(h("p", { class: "empty", text: err.message }));
  }
}

function snapshot(data) {
  return JSON.stringify([data.report.status, data.notifications.length, data.matches.map((m) => [m.id, m.status])]);
}

/** Re-check an open case every 15 s; re-render only when something changed. */
async function pollCase() {
  const code = state.caseCode;
  if (!code || document.hidden || $("#verify-dialog").open) return;
  if (document.activeElement?.closest("#case form")) return; // don't disturb typing
  try {
    const data = await api(`/api/reports/${encodeURIComponent(code.split(".")[0])}`, { code });
    if (snapshot(data) !== state.caseSnapshot) {
      await openCase(code);
      toast("Your case has an update");
    }
  } catch { /* transient network errors are fine to skip */ }
}

// ------------------------------------------------------------------- board
let boardTimer;
async function loadBoard() {
  const grid = $("#board-grid");
  const params = new URLSearchParams({ kind: "found" });
  const q = $("#board-q").value.trim();
  const category = $("#board-category").value;
  if (q) params.set("q", q);
  if (category) params.set("category", category);
  const zone = $("#board-zone").value;
  if (zone) params.set("zone", zone);
  try {
    const items = await api(`/api/board?${params}`);
    $("#board-count").textContent = `${items.length} item(s) shown`;
    if (!items.length) {
      grid.replaceChildren(h("li", { class: "empty", style: "grid-column:1/-1", text: "No found items match that search." }));
      return;
    }
    grid.replaceChildren(...items.map((item) =>
      h("li", {},
        h("article", { class: "card item" },
          thumb(item),
          h("div", { class: "item-body" },
            h("h3", { text: item.attributes.title }),
            h("p", { class: "item-meta" },
              h("span", { text: item.zone }),
              h("span", { text: timeAgo(item.occurred_at) })),
            h("ul", { class: "chips", "aria-label": "Attributes" },
              [label(item.attributes.category), item.attributes.color, item.attributes.brand]
                .filter(Boolean).map((t) => h("li", { class: "chip", text: t })))),
          h("div", { class: "item-foot" },
            h("a", { class: "btn btn-ghost", href: "#report", onclick: () => prefillLost(item) }, "This might be mine"))))));
  } catch (err) {
    grid.replaceChildren(h("li", { class: "empty", style: "grid-column:1/-1", text: err.message }));
  }
}

function prefillLost(item) {
  setKind("lost");
  const form = $("#report-form");
  form.elements.description.value = `${item.attributes.title}. `;
  form.elements.zone.value = item.zone;
  setTimeout(() => { form.elements.description.focus(); }, 350);
  toast("Describe it in your own words. The agents will check if it's a match.");
}

// ------------------------------------------------------------- campus map
const SVG_NS = "http://www.w3.org/2000/svg";
function s(tag, attrs = {}, ...children) {
  const el = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "text") el.textContent = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v);
  }
  el.append(...children.filter(Boolean));
  return el;
}

async function loadInsights() {
  try {
    const data = await api("/api/insights");
    const map = $("#campus-map");
    const byName = Object.fromEntries(data.zones.map((z) => [z.name, z]));
    const links = [["Main Gate", "Admin Block"], ["Admin Block", "Library"], ["Library", "Academic Block A"],
      ["Academic Block A", "Academic Block B"], ["Academic Block B", "Labs Block"], ["Library", "Canteen"],
      ["Canteen", "Auditorium"], ["Auditorium", "Parking"], ["Parking", "Main Gate"], ["Main Gate", "Bus Stop"],
      ["Labs Block", "Sports Ground"], ["Sports Ground", "Girls Hostel"], ["Academic Block B", "Boys Hostel"]];
    const roads = links.filter(([a, b]) => byName[a] && byName[b])
      .map(([a, b]) => s("line", { class: "path", x1: byName[a].x, y1: byName[a].y, x2: byName[b].x, y2: byName[b].y }));
    const zones = data.zones.map((z) => {
      const total = z.found + z.lost;
      const g = s("g", {
        class: "zone", tabindex: "0", role: "button", "data-zone": z.name,
        "aria-label": `${z.name}: ${z.found} found, ${z.lost} lost. Show items found here.`,
        onclick: () => selectZone(z.name),
        onkeydown: (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); selectZone(z.name); } },
      },
      z.found ? s("circle", { class: "found", cx: z.x, cy: z.y, r: 22 + z.found * 9 }) : null,
      z.lost ? s("circle", { class: "lost", cx: z.x, cy: z.y, r: 22 + z.lost * 9 + (z.found ? 6 : 0) }) : null,
      s("circle", { class: "base", cx: z.x, cy: z.y, r: 18 }),
      s("text", { class: "count", x: z.x, y: z.y + 5, "text-anchor": "middle", text: String(total) }),
      s("text", { x: z.x, y: z.y + 44, "text-anchor": "middle", text: z.name }));
      return g;
    });
    map.replaceChildren(...roads, ...zones);
    $("#hotspot-text").textContent = data.hotspot
      ? `Hotspot right now: ${data.hotspot}. Select a place to filter the board.`
      : "Open reports by location. Select a place to filter the board.";
    highlightZone($("#board-zone").value);
  } catch { /* the map is an enhancement; the board still works */ }
}

function highlightZone(name) {
  for (const g of document.querySelectorAll("#campus-map .zone")) {
    const active = g.dataset.zone === name;
    g.classList.toggle("is-active", active);
    g.setAttribute("aria-pressed", String(active));
  }
}

function selectZone(name) {
  const select = $("#board-zone");
  select.value = select.value === name ? "" : name;
  highlightZone(select.value);
  loadBoard();
}

function refreshAll() {
  refreshStats();
  loadBoard();
  loadInsights();
}

async function refreshStats() {
  try {
    const s = await api("/api/stats");
    for (const key of ["found", "lost", "matches", "returned"]) $(`#stat-${key}`).textContent = String(s[key]);
  } catch { /* stats are decorative; ignore */ }
}

async function init() {
  initTabs();
  initPhoto();
  setKind("lost");
  $("#occurred_at").value = localNow();
  $("#occurred_at").max = localNow();
  $("#report-form").addEventListener("submit", submitReport);
  $("#verify-form").addEventListener("submit", submitAnswers);
  $("#verify-cancel").addEventListener("click", () => $("#verify-dialog").close());
  $("#track-form").addEventListener("submit", (e) => { e.preventDefault(); openCase($("#tracking").value); });
  $("#board-filters").addEventListener("submit", (e) => e.preventDefault());
  $("#board-q").addEventListener("input", () => { clearTimeout(boardTimer); boardTimer = setTimeout(loadBoard, 250); });
  $("#board-category").addEventListener("change", loadBoard);
  $("#board-zone").addEventListener("change", () => { loadBoard(); highlightZone($("#board-zone").value); });
  $("#board-grid").replaceChildren(...Array.from({ length: 3 }, () => h("li", { class: "skeleton", "aria-hidden": "true" })));
  renderSaved();

  try {
    const meta = await api("/api/meta");
    state.zones = meta.zones;
    $("#zone").append(...meta.zones.map((z) => h("option", { value: z, text: z })));
    $("#board-category").append(...meta.categories.map((c) => h("option", { value: c, text: label(c) })));
    $("#board-zone").append(...meta.zones.map((z) => h("option", { value: z, text: z })));
    $("#ai-status").textContent = meta.ai_enabled ? "Gemini agents on duty" : "Agents on duty";
  } catch { toast("Could not load campus locations. Please refresh."); }
  refreshStats();
  loadBoard();
  loadInsights();
  setInterval(pollCase, 15000);
}

init();
