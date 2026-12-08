// Lost & Found Detective: web client.
// No framework and no innerHTML with data: every node is built with textContent, so it is XSS-safe.

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
const view = $("#view");
const CASES_KEY = "lfd.cases.v2";

const state = {
  meta: { zones: [], categories: [], ai_enabled: false },
  items: [],
  filters: { q: "", category: "", zone: "", sort: "new" },
  insights: null,
  poll: null,
  claim: null,
};

// ------------------------------------------------------------------ helpers
function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value === null || value === undefined || value === false) continue;
    if (key === "class") el.className = value;
    else if (key === "text") el.textContent = value;
    else if (key === "style") el.style.cssText = value;
    else if (key.startsWith("on")) el.addEventListener(key.slice(2), value);
    else el.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children.flat(Infinity)) {
    if (child === null || child === undefined || child === false) continue;
    el.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return el;
}

function svg(tag, attrs = {}, ...children) {
  const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
  el.append(...children.filter(Boolean));
  return el;
}

async function api(path, { method = "GET", body, json, token } = {}) {
  const headers = {};
  if (token) headers["X-Tracking-Code"] = token;
  if (json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(json);
  }
  let res;
  try {
    res = await fetch(path, { method, headers, body, signal: AbortSignal.timeout(60000) });
  } catch (err) {
    throw new Error(err.name === "TimeoutError"
      ? "This is taking longer than usual. Please try again."
      : "Can't reach the server. Check your connection and try again.");
  }
  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = new Error(readError(data) || `Something went wrong (${res.status}).`);
    err.status = res.status;
    throw err;
  }
  return data;
}

function readError(data) {
  if (typeof data.detail === "string") return data.detail;
  if (Array.isArray(data.detail) && data.detail[0]) {
    const loc = data.detail[0].loc || [];
    const field = String(loc[loc.length - 1] || "").replace(/_/g, " ");
    return `${field ? `${field[0].toUpperCase()}${field.slice(1)}: ` : ""}${data.detail[0].msg}`;
  }
  return "";
}

const label = (s) => s.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());
const pct = (n) => Math.round(n * 100);

function ago(iso) {
  const mins = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins} min ago`;
  const hours = Math.round(mins / 60);
  if (hours < 24) return `${hours} h ago`;
  const days = Math.round(hours / 24);
  return days === 1 ? "yesterday" : `${days} days ago`;
}

function toast(message) {
  const el = $("#toast");
  el.textContent = message;
  el.hidden = false;
  clearTimeout(toast.t);
  toast.t = setTimeout(() => { el.hidden = true; }, 3500);
}

function busy(button, on) {
  button.disabled = on;
  button.classList.toggle("is-busy", on);
}

async function copy(text) {
  try { await navigator.clipboard.writeText(text); toast("Copied"); }
  catch { toast("Select the text and copy it manually"); }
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

function media(report, cls = "") {
  const cat = report.attributes.category;
  return h("div", { class: `media cat-${cat} ${cls}` },
    report.has_image
      ? h("img", { src: `/api/reports/${encodeURIComponent(report.id)}/image`, alt: "", loading: "lazy" })
      : svg("svg", { viewBox: "0 0 24 24", "aria-hidden": "true" }, svg("path", { d: ICONS[cat] || ICONS.other })));
}

// --------------------------------------------------------------- my cases
function cases() {
  try { return JSON.parse(localStorage.getItem(CASES_KEY) || "[]"); } catch { return []; }
}
function saveCase(entry) {
  const list = cases().filter((c) => c.id !== entry.id);
  list.unshift(entry);
  localStorage.setItem(CASES_KEY, JSON.stringify(list.slice(0, 20)));
  updateNavCount();
}
function forgetCase(id) {
  localStorage.setItem(CASES_KEY, JSON.stringify(cases().filter((c) => c.id !== id)));
  updateNavCount();
}
const findCase = (id) => cases().find((c) => c.id === id);
function updateNavCount() {
  const n = cases().length;
  const el = $("#nav-count");
  el.hidden = n === 0;
  el.textContent = String(n);
}

// ------------------------------------------------------------------ router
const ROUTES = [
  [/^#?\/?$/, "browse", renderBrowse],
  [/^#\/report$/, "report", renderReport],
  [/^#\/case\/([\w-]+)$/, "reports", renderCase],
  [/^#\/reports$/, "reports", renderReports],
  [/^#\/about$/, "about", renderAbout],
];

async function route() {
  clearInterval(state.poll);
  const [path, query = ""] = (location.hash || "#/").split("?");
  const params = new URLSearchParams(query);
  const found = ROUTES.find(([re]) => re.test(path)) || ROUTES[0];
  const [re, nav, render] = found;
  const args = path.match(re)?.slice(1) || [];
  for (const a of $$(".nav a")) {
    if (a.dataset.nav === nav) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  }
  window.scrollTo(0, 0);
  await render(...args, params);
  const heading = $("h1", view);
  document.title = heading ? `${heading.textContent} · Lost & Found Detective` : "Lost & Found Detective";
}

function focusHeading() {
  const heading = $("h1", view);
  if (heading) { heading.tabIndex = -1; heading.focus({ preventScroll: true }); }
}

// ------------------------------------------------------------------ browse
const ref = (id) => `LF-${id.slice(-5).toUpperCase().replace(/[^A-Z0-9]/g, "X")}`;
const stamp = (iso) => new Date(iso).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

async function renderBrowse() {
  view.replaceChildren(
    h("div", { class: "wrap page" },
      h("div", { class: "page-head" },
        h("div", {},
          h("h1", { text: "Found items" }),
          h("p", { id: "browse-sub", text: "Things handed in around campus that haven't been collected yet." })),
        h("div", { class: "head-actions" },
          h("a", { class: "btn", href: "#/report?kind=found" }, "Hand in an item"),
          h("a", { class: "btn btn-primary", href: "#/report?kind=lost" }, "Report a lost item"))),
      campusPanel(),
      h("section", { class: "inventory", "aria-labelledby": "inv-title" },
        h("h2", { id: "inv-title", class: "sr-only", text: "Item list" }),
        h("form", { class: "toolbar", role: "search", onsubmit: (e) => e.preventDefault() },
          h("div", { class: "search" },
            svg("svg", { viewBox: "0 0 24 24", "aria-hidden": "true" }, svg("circle", { cx: 11, cy: 11, r: 7 }), svg("path", { d: "m20 20-3.5-3.5" })),
            h("label", { for: "q", class: "sr-only", text: "Search" }),
            h("input", { id: "q", type: "search", placeholder: "Search by name, colour or brand", maxlength: "60", value: state.filters.q,
              oninput: (e) => { state.filters.q = e.target.value; renderResults(); } })),
          h("label", { for: "f-category", class: "sr-only", text: "Category" }),
          h("select", { id: "f-category", onchange: (e) => { state.filters.category = e.target.value; renderResults(); } }),
          h("label", { for: "f-zone", class: "sr-only", text: "Location" }),
          h("select", { id: "f-zone", onchange: (e) => setZone(e.target.value) }),
          h("label", { for: "sort", class: "sr-only", text: "Sort" }),
          h("select", { id: "sort", onchange: (e) => { state.filters.sort = e.target.value; renderResults(); } },
            h("option", { value: "new", text: "Newest first" }),
            h("option", { value: "old", text: "Oldest first" }))),
        h("p", { class: "count-line", id: "results-label", role: "status", text: "Loading items…" }),
        h("div", { class: "list", id: "results" }, Array.from({ length: 5 }, () => h("div", { class: "skeleton", style: "height:64px;margin:8px 12px" }))))));
  $("#sort").value = state.filters.sort;
  focusHeading();

  const [items, stats, insights] = await Promise.all([
    api("/api/board?kind=found").catch(() => null),
    api("/api/stats").catch(() => null),
    api("/api/insights").catch(() => null),
  ]);
  if (stats) {
    $("#browse-sub").textContent = `${stats.found} handed in so far, ${stats.returned} back with their owners, ${stats.lost} reported lost.`;
  }
  if (!items) {
    $("#results-label").textContent = "";
    $("#results").replaceChildren(h("div", { class: "empty" },
      h("h3", { text: "The list didn't load" }), h("p", { text: "Check your connection and try again." }),
      h("button", { class: "btn", onclick: renderBrowse }, "Try again")));
    return;
  }
  state.items = items;
  state.insights = insights;
  drawCampus();
  renderResults();
}

function filtered() {
  const { q, category, zone, sort } = state.filters;
  const needle = q.trim().toLowerCase();
  const list = state.items.filter((it) => {
    if (category && it.attributes.category !== category) return false;
    if (zone && it.zone !== zone) return false;
    if (!needle) return true;
    const hay = `${it.attributes.title} ${it.description} ${it.attributes.keywords.join(" ")} ${it.attributes.color} ${it.attributes.brand} ${ref(it.id)}`;
    return hay.toLowerCase().includes(needle);
  });
  list.sort((a, b) => (sort === "old" ? 1 : -1) * (new Date(a.occurred_at) - new Date(b.occurred_at)));
  return list;
}

function fillSelect(select, allText, options, current) {
  select.replaceChildren(h("option", { value: "", text: allText }),
    ...options.map(([value, text, n]) => h("option", { value, text: `${text} (${n})` })));
  select.value = current;
}

function renderResults() {
  const { category, zone } = state.filters;
  const base = state.items;
  const byCat = (c) => base.filter((it) => it.attributes.category === c && (!zone || it.zone === zone)).length;
  const byZone = (z) => base.filter((it) => it.zone === z && (!category || it.attributes.category === category)).length;
  fillSelect($("#f-category"), "All categories",
    state.meta.categories.filter((c) => byCat(c) > 0 || c === category).map((c) => [c, label(c), byCat(c)]), category);
  fillSelect($("#f-zone"), "All locations",
    state.meta.zones.filter((z) => byZone(z) > 0 || z === zone).map((z) => [z, z, byZone(z)]), zone);

  const list = filtered();
  const filteredOut = base.length - list.length;
  $("#results-label").textContent = filteredOut
    ? `Showing ${list.length} of ${base.length}`
    : `${list.length} ${list.length === 1 ? "item" : "items"} waiting to be collected`;

  const box = $("#results");
  if (!list.length) {
    box.replaceChildren(h("div", { class: "empty" },
      h("h3", { text: base.length ? "No items match those filters" : "Nothing has been handed in yet" }),
      h("p", { text: "If you've lost something, report it. You'll be told as soon as a matching item is handed in." }),
      h("a", { class: "btn btn-primary", href: "#/report?kind=lost" }, "Report a lost item")));
    return;
  }
  box.replaceChildren(
    h("div", { class: "list-head", "aria-hidden": "true" },
      h("span"), h("span", { text: "Item" }), h("span", { text: "Category" }), h("span", { text: "Found at" }), h("span", { text: "Handed in" })),
    ...list.map((it) =>
      h("button", { type: "button", class: "list-row", onclick: () => openItem(it), "aria-label": `${it.attributes.title}, ${it.zone}, ${stamp(it.occurred_at)}` },
        media(it, "thumb"),
        h("span", { class: "li-main" },
          h("span", { class: "li-title", text: it.attributes.title }),
          h("span", { class: "li-sub", text: `${ref(it.id)} · ${it.description}` })),
        h("span", { class: "li-cat", text: label(it.attributes.category) }),
        h("span", { class: "li-zone", text: it.zone }),
        h("span", { class: "li-date", title: ago(it.occurred_at), text: stamp(it.occurred_at) }))));
}

function openItem(it) {
  const dlg = $("#item-dialog");
  const a = it.attributes;
  dlg.replaceChildren(
    h("div", { class: "dialog-body" },
      h("div", { class: "dialog-head" },
        h("div", {}, h("p", { class: "ref", text: ref(it.id) }), h("h2", { id: "item-dialog-title", text: a.title })),
        h("button", { class: "icon-btn", "aria-label": "Close", onclick: () => dlg.close() }, "×")),
      it.has_image ? media(it, "item-photo") : null,
      h("p", { text: it.description }),
      h("dl", { class: "facts" },
        h("dt", { text: "Found at" }), h("dd", { text: it.zone }),
        h("dt", { text: "Handed in" }), h("dd", { text: new Date(it.occurred_at).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" }) }),
        h("dt", { text: "Category" }), h("dd", { text: label(a.category) }),
        a.color ? [h("dt", { text: "Colour" }), h("dd", { text: label(a.color) })] : null,
        a.brand ? [h("dt", { text: "Brand" }), h("dd", { text: a.brand.toUpperCase() })] : null,
        a.features.length ? [h("dt", { text: "Marks" }), h("dd", { text: a.features.join(", ") })] : null),
      h("p", { class: "hint", text: "Think it's yours? Report it as lost and describe it in your own words. If it matches, you'll be asked two questions about it before you can collect it." }),
      h("div", { class: "dialog-actions" },
        h("button", { class: "btn", onclick: () => dlg.close() }, "Close"),
        h("a", { class: "btn btn-primary", href: `#/report?kind=lost&item=${encodeURIComponent(it.id)}`, onclick: () => dlg.close() }, "This is mine"))));
  dlg.showModal();
}

// -------------------------------------------------------------- 3D campus
const ROADS = [["Main Gate", "Admin Block"], ["Admin Block", "Library"], ["Library", "Academic Block A"],
  ["Academic Block A", "Academic Block B"], ["Academic Block B", "Labs Block"], ["Library", "Canteen"],
  ["Canteen", "Auditorium"], ["Auditorium", "Parking"], ["Parking", "Main Gate"], ["Main Gate", "Bus Stop"],
  ["Labs Block", "Sports Ground"], ["Sports Ground", "Girls Hostel"], ["Academic Block B", "Boys Hostel"]];
const VIEW = { spin: -38, tilt: 58 };

function campusPanel() {
  return h("section", { class: "campus", "aria-labelledby": "campus-title" },
    h("div", { class: "campus-stage", id: "campus-stage" }, h("div", { class: "campus-world", id: "campus-world" })),
    h("div", { class: "campus-side" },
      h("h2", { id: "campus-title", text: "By location" }),
      h("table", { class: "loc-table" },
        h("thead", {}, h("tr", {}, h("th", { text: "Place" }), h("th", { text: "Found" }), h("th", { text: "Lost" }))),
        h("tbody", { id: "hotspots" })),
      h("p", { class: "campus-foot" },
        "Block height shows items handed in, orange pins show lost reports. Drag to turn the map, select a block to filter. ",
        h("button", { type: "button", class: "btn-link", onclick: () => setView(-38, 58) }, "Reset view"))));
}

function setView(spin, tilt) {
  VIEW.spin = spin;
  VIEW.tilt = Math.max(35, Math.min(70, tilt));
  const stage = $("#campus-stage");
  if (!stage) return;
  stage.style.setProperty("--spin", `${VIEW.spin}deg`);
  stage.style.setProperty("--tilt", `${VIEW.tilt}deg`);
}

function drawCampus() {
  const world = $("#campus-world");
  if (!world || !state.insights) return;
  const zones = state.insights.zones;
  const at = Object.fromEntries(zones.map((z) => [z.name, z]));
  const max = Math.max(1, ...zones.map((z) => z.found));
  const ground = h("div", { class: "ground" },
    svg("svg", { viewBox: "0 0 660 520", "aria-hidden": "true" },
      ...ROADS.filter(([a, b]) => at[a] && at[b]).map(([a, b]) =>
        svg("line", { class: "road", x1: at[a].x + 80, y1: at[a].y + 50, x2: at[b].x + 80, y2: at[b].y + 50 }))));
  const buildings = zones.map((z) =>
    h("button", {
      type: "button",
      class: `bldg${z.found ? " has-found" : ""}${state.filters.zone === z.name ? " is-active" : ""}`,
      style: `left:${z.x - 250}px;top:${z.y - 210}px;--h:${8 + Math.round((z.found / max) * 64)}px`,
      "data-zone": z.name,
      "aria-pressed": String(state.filters.zone === z.name),
      "aria-label": `${z.name}: ${z.found} handed in, ${z.lost} reported lost`,
      onclick: () => setZone(state.filters.zone === z.name ? "" : z.name),
    },
    h("span", { class: "face s1" }), h("span", { class: "face s2" }), h("span", { class: "face s3" }), h("span", { class: "face s4" }),
    h("span", { class: "face top" }, h("span", { class: "count", "aria-hidden": "true", text: z.found ? String(z.found) : "" })),
    z.lost ? h("span", { class: "pin", "aria-hidden": "true" },
      h("span", { class: "pin-body" }, h("span", { class: "pin-dot", text: String(z.lost) }), h("span", { class: "pin-stem" }))) : null));
  const tags = zones.map((z) => h("span", { class: "tag", style: `left:${z.x - 250}px;top:${z.y - 210}px`, "aria-hidden": "true" }, h("span", { text: z.name })));
  world.replaceChildren(ground, ...tags, ...buildings);
  setView(VIEW.spin, VIEW.tilt);
  enableDrag();

  const rows = [...zones].filter((z) => z.found + z.lost).sort((a, b) => (b.found + b.lost) - (a.found + a.lost));
  $("#hotspots").replaceChildren(...rows.map((z) =>
    h("tr", { class: state.filters.zone === z.name ? "is-active" : "", "data-zone": z.name },
      h("td", {}, h("button", { type: "button", class: "btn-link plain", onclick: () => setZone(state.filters.zone === z.name ? "" : z.name) }, z.name)),
      h("td", { text: String(z.found) }),
      h("td", { class: z.lost ? "lost-n" : "", text: String(z.lost) }))));
}

function enableDrag() {
  const stage = $("#campus-stage");
  if (!stage || stage.dataset.drag) return;
  stage.dataset.drag = "1";
  let start = null;
  stage.addEventListener("pointerdown", (e) => {
    if (e.target.closest("button")) return;
    start = { x: e.clientX, y: e.clientY, spin: VIEW.spin, tilt: VIEW.tilt };
    stage.setPointerCapture(e.pointerId);
    stage.classList.add("is-dragging");
  });
  stage.addEventListener("pointermove", (e) => {
    if (start) setView(start.spin + (e.clientX - start.x) * 0.4, start.tilt - (e.clientY - start.y) * 0.2);
  });
  const end = () => { start = null; stage.classList.remove("is-dragging"); };
  stage.addEventListener("pointerup", end);
  stage.addEventListener("pointercancel", end);
}

function setZone(name) {
  state.filters.zone = name;
  for (const b of $$(".bldg")) {
    const on = b.dataset.zone === name;
    b.classList.toggle("is-active", on);
    b.setAttribute("aria-pressed", String(on));
  }
  for (const r of $$("#hotspots tr")) r.classList.toggle("is-active", r.dataset.zone === name);
  renderResults();
}

// ------------------------------------------------------------------ report
const STEPS = ["Item", "Where & when", "Your details"];

async function renderReport(params) {
  const kind = params.get("kind") === "found" ? "found" : "lost";
  const fromItem = state.items.find((it) => it.id === params.get("item"));
  const draft = {
    kind,
    description: fromItem ? `${fromItem.attributes.title}. ` : "",
    zone: fromItem ? fromItem.zone : "",
    when: localInput(new Date()),
    spot: "", name: "", secret: "", file: null,
  };
  let step = 0;

  const root = h("div", { class: "narrow page" });
  view.replaceChildren(root);

  function paint() {
    const isFound = draft.kind === "found";
    const stepsEl = h("ol", { class: "steps", "aria-label": "Progress" }, STEPS.map((s, i) =>
      h("li", { "data-state": i < step ? "done" : i === step ? "current" : "todo", "aria-current": i === step ? "step" : null }, `${i + 1}. ${s}`)));

    const kindSwitch = h("div", { class: "kind-switch", role: "radiogroup", "aria-label": "Report type" },
      [["lost", "I lost something"], ["found", "I found something"]].map(([v, t]) =>
        h("div", { class: "kind-opt" },
          h("input", { type: "radio", name: "kind", id: `kind-${v}`, value: v, checked: draft.kind === v,
            onchange: () => { draft.kind = v; history.replaceState(null, "", `#/report?kind=${v}`); paint(); } }),
          h("label", { for: `kind-${v}`, text: t }))));

    let body;
    if (step === 0) {
      body = h("fieldset", {},
        h("legend", { text: isFound ? "What did you find?" : "What did you lose?" }),
        photoPicker(draft),
        field("description", "Description", h("textarea", { id: "description", required: true, minlength: "10", maxlength: "1000",
          placeholder: isFound ? "e.g. Blue steel water bottle with a dent on the cap" : "e.g. Black HP laptop charger with a braided cable",
          "aria-describedby": "description-hint", oninput: (e) => { draft.description = e.target.value; } }, draft.description),
        "Colour, brand, size, stickers, scratches. English, Telugu, Hindi and Tamil all work.", true));
    } else if (step === 1) {
      body = h("fieldset", {},
        h("legend", { text: isFound ? "Where and when did you find it?" : "Where and when did you lose it?" }),
        h("div", { class: "row" },
          field("zone", "Location", h("select", { id: "zone", required: true, onchange: (e) => { draft.zone = e.target.value; } },
            h("option", { value: "", text: "Choose a place" }),
            state.meta.zones.map((z) => h("option", { value: z, text: z, selected: z === draft.zone }))), null, true),
          field("when", isFound ? "Found on" : "Lost on", h("input", { id: "when", type: "datetime-local", required: true, value: draft.when,
            max: localInput(new Date()), oninput: (e) => { draft.when = e.target.value; } }), null, true)),
        field("spot", isFound ? "Where is it now?" : "Exact spot", h("input", { id: "spot", maxlength: "120", value: draft.spot,
          placeholder: isFound ? "e.g. Handed to the library front desk" : "e.g. 2nd floor reading hall",
          oninput: (e) => { draft.spot = e.target.value; } }), isFound ? "Only shared with the owner after they're verified." : null));
    } else {
      body = h("fieldset", {},
        h("legend", { text: "Your details" }),
        field("name", "Your name", h("input", { id: "name", required: true, minlength: "2", maxlength: "60", autocomplete: "name", value: draft.name,
          oninput: (e) => { draft.name = e.target.value; } }), null, true),
        isFound ? field("secret", "A detail only the owner would know", h("textarea", { id: "secret", required: true, minlength: "8", maxlength: "500",
          placeholder: "e.g. The lock screen shows a cat; there's a crack near the charging port",
          oninput: (e) => { draft.secret = e.target.value; } }, draft.secret),
          h("span", { class: "secret-note" },
            svg("svg", { viewBox: "0 0 24 24", "aria-hidden": "true" }, svg("path", { d: "M12 3l7 3v5c0 4.5-3 8.3-7 10-4-1.7-7-5.5-7-10V6z" })),
            "This is never shown on the site. Anyone claiming the item is asked about it, so only the owner can collect."), true) : null,
        h("h3", { class: "label", text: "Check your report" }),
        h("dl", { class: "review" },
          reviewRow("Type", isFound ? "Found item" : "Lost item", null),
          reviewRow("Photo", draft.file ? draft.file.name : "None", 0),
          reviewRow("Description", draft.description, 0),
          reviewRow("Location", [draft.zone, draft.spot].filter(Boolean).join(" · "), 1),
          reviewRow(isFound ? "Found on" : "Lost on", new Date(draft.when).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }), 1)));
    }

    const error = h("p", { class: "form-error", id: "form-error", role: "alert", hidden: true });
    const back = step > 0 ? h("button", { type: "button", class: "btn", onclick: () => { step -= 1; paint(); } }, "Back") : h("a", { class: "btn", href: "#/" }, "Cancel");
    const next = h("button", { type: "submit", class: "btn btn-primary", id: "next" },
      h("span", { class: "spinner", "aria-hidden": "true" }),
      h("span", { text: step < 2 ? "Continue" : "Submit report" }));

    const form = h("form", { novalidate: true, onsubmit: async (e) => {
      e.preventDefault();
      if (!validateStep(form, error, draft)) return;
      if (step < 2) { step += 1; paint(); return; }
      await submit(draft, next, error);
    } }, body, error, h("div", { class: "form-nav" }, back, next));

    root.replaceChildren(
      h("div", { class: "page-head" }, h("div", {},
        h("h1", { text: isFound ? "Report a found item" : "Report a lost item" }),
        h("p", { text: "You'll get a tracking code to follow up on this report." }))),
      step === 0 ? kindSwitch : null,
      stepsEl,
      h("div", { class: "panel panel-pad" }, form));
    $("textarea, select, input:not([type=radio]):not([type=file])", form)?.focus({ preventScroll: true });
  }

  function reviewRow(name, value, goTo) {
    return [h("dt", { text: name }), h("dd", { text: value || "Not given" }),
      goTo === null ? h("span") : h("button", { type: "button", class: "btn-link", onclick: () => { step = goTo; paint(); } }, "Edit")];
  }

  paint();
}

function field(id, text, control, hint, required = false) {
  const hintId = hint ? `${id}-hint` : null;
  if (hintId && !control.getAttribute("aria-describedby")) control.setAttribute("aria-describedby", hintId);
  return h("div", { class: "field" },
    h("label", { for: id }, text, required ? h("span", { class: "req", "aria-hidden": "true", text: "*" }) : h("span", { class: "opt", text: " (optional)" })),
    control,
    hint ? h("p", { class: "hint", id: hintId }, hint) : null);
}

function photoPicker(draft) {
  const preview = h("div", { class: "drop-preview" },
    draft.file ? h("img", { src: URL.createObjectURL(draft.file), alt: "" })
      : svg("svg", { viewBox: "0 0 24 24", "aria-hidden": "true" }, svg("path", { d: "M4 7h3l2-3h6l2 3h3v13H4z" }), svg("circle", { cx: 12, cy: 13, r: 3.5 })));
  const text = h("div", { class: "drop-text" },
    h("b", { text: draft.file ? "Photo added" : "Add a photo" }),
    h("span", { text: draft.file ? `${draft.file.name} (select to change)` : "Optional. A clear photo makes a match more likely." }));
  const input = h("input", { type: "file", id: "photo", accept: "image/jpeg,image/png,image/webp", "aria-label": "Photo of the item (optional)",
    onchange: async (e) => {
      const file = e.target.files[0];
      if (!file) return;
      try {
        draft.file = await shrinkImage(file);
        const holder = input.closest(".drop");
        holder.replaceWith(photoPicker(draft));
      } catch (err) { toast(err.message); }
    } });
  const drop = h("label", { class: "drop" }, input, preview, text);
  ["dragenter", "dragover"].forEach((t) => drop.addEventListener(t, () => drop.classList.add("is-drag")));
  ["dragleave", "drop"].forEach((t) => drop.addEventListener(t, () => drop.classList.remove("is-drag")));
  return drop;
}

/** Downscale big photos in the browser: faster uploads, smaller storage, same AI accuracy. */
async function shrinkImage(file) {
  if (!["image/jpeg", "image/png", "image/webp"].includes(file.type)) throw new Error("Please choose a JPEG, PNG or WebP photo.");
  const bitmap = await createImageBitmap(file).catch(() => null);
  if (!bitmap) throw new Error("That photo couldn't be read. Try another one.");
  const maxSide = 1600;
  if (file.size < 1.5 * 1024 * 1024 && Math.max(bitmap.width, bitmap.height) <= maxSide) return file;
  const scale = Math.min(1, maxSide / Math.max(bitmap.width, bitmap.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(bitmap.width * scale);
  canvas.height = Math.round(bitmap.height * scale);
  canvas.getContext("2d").drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.85));
  if (!blob || blob.size > 5 * 1024 * 1024) throw new Error("That photo is too large. Try a smaller one.");
  return new File([blob], file.name.replace(/\.\w+$/, ".jpg"), { type: "image/jpeg" });
}

function validateStep(form, error, draft) {
  error.hidden = true;
  let first = null;
  for (const el of $$("input:not([type=radio]):not([type=file]), select, textarea", form)) {
    const ok = el.checkValidity();
    el.setAttribute("aria-invalid", String(!ok));
    if (!ok && !first) first = el;
  }
  if (draft.when && new Date(draft.when) > new Date(Date.now() + 5 * 60000)) first = first || $("#when", form);
  if (first) {
    const name = first.labels?.[0]?.firstChild?.textContent || "this field";
    error.textContent = first.id === "when" && first.checkValidity() ? "The date can't be in the future." : `Please complete “${name}”.`;
    error.hidden = false;
    first.setAttribute("aria-invalid", "true");
    first.focus();
    return false;
  }
  return true;
}

async function submit(draft, button, error) {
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

  const status = h("p", { class: "hint", role: "status", text: `Checking it against every open ${draft.kind === "lost" ? "found" : "lost"} report. This usually takes under 10 seconds.` });
  button.closest(".form-nav").after(status);
  button.lastChild.textContent = "Submitting…";
  try {
    const res = await api("/api/reports", { method: "POST", body: data });
    saveCase({ id: res.report.id, token: res.tracking_code, kind: res.report.kind, title: res.report.attributes.title, created: res.report.created_at });
    location.hash = `#/case/${res.report.id}?new=1`;
  } catch (err) {
    status.remove();
    button.lastChild.textContent = "Submit report";
    busy(button, false);
    error.textContent = err.message;
    error.hidden = false;
  }
}

function localInput(date) {
  const d = new Date(date);
  d.setMinutes(d.getMinutes() - d.getTimezoneOffset());
  return d.toISOString().slice(0, 16);
}

// -------------------------------------------------------------------- case
const STAGES = {
  lost: ["Reported", "Match found", "Ownership verified", "Returned"],
  found: ["Reported", "Possible owner", "Owner verified", "Handed over"],
};

function stageOf(data) {
  if (data.report.status === "resolved") return 3;
  if (data.matches.some((m) => m.status === "verified" || m.status === "returned")) return 2;
  if (data.matches.length) return 1;
  return 0;
}

async function renderCase(id, params) {
  const saved = findCase(id);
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

function snapshot(d) {
  return JSON.stringify([d.report.status, d.notifications.length, d.matches.map((m) => [m.id, m.status])]);
}

async function pollCase(id) {
  const saved = findCase(id);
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

function paintCase(id, saved, data, isNew) {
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
          h("div", { class: "who" }, h("b", { text: e.agent }), e.duration_ms != null ? h("span", { class: "ms", text: fmtMs(e.duration_ms) }) : null),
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

const SIGNALS = [["category", "Category"], ["attributes", "Colour & brand"], ["text", "Description"],
  ["semantic", "Meaning (AI)"], ["time", "Timing"], ["location", "Distance"]];
const VERDICT = { same: ["Same item", "badge-green"], possibly_same: ["Possibly the same", "badge-amber"], different: ["Different item", "badge-red"] };

function matchRow(m, id, saved, isLost) {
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
        h("div", { class: "bars" }, SIGNALS.filter(([k]) => m.breakdown[k] != null).map(([k, name]) => [
          h("span", { text: name }),
          h("span", { class: "bar", role: "img", "aria-label": `${name}: ${pct(m.breakdown[k])}%` }, h("i", { style: `width:${pct(m.breakdown[k])}%` })),
          h("span", { class: "v", text: `${pct(m.breakdown[k])}%` })]))),
      m.status === "locked" ? h("p", { class: "hint", style: "margin-top:10px", text: "Locked after 3 unsuccessful attempts. Contact the help desk if this is yours." }) : null,
      actions.length ? h("div", { class: "match-actions" }, actions) : null));
}

const fmtMs = (ms) => (ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`);

async function startClaim(m, id, saved, button) {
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

async function submitAnswers(e) {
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

function renderCodeEntry(id) {
  const input = h("input", { id: "code", required: true, autocomplete: "off", spellcheck: "false", placeholder: id ? "Paste your tracking code" : "rep_xxxx.xxxxxxxx" });
  view.replaceChildren(h("div", { class: "narrow page" },
    h("div", { class: "page-head" }, h("div", {}, h("h1", { text: "Open a case" }), h("p", { text: "Enter the tracking code you got when you filed the report." }))),
    h("form", { class: "panel panel-pad stack", onsubmit: (e) => { e.preventDefault(); openWithCode(input.value, id); } },
      field("code", "Tracking code", input, null, true),
      h("div", {}, h("button", { class: "btn btn-primary" }, "Open case")))));
  focusHeading();
}

function openWithCode(raw, expectedId) {
  const value = raw.trim();
  let [id, token] = value.includes(".") ? value.split(".") : [expectedId, value];
  if (!id || !token) { toast("That doesn't look like a tracking code."); return; }
  saveCase({ id, token, kind: "", title: "Case", created: new Date().toISOString() });
  if (location.hash === `#/case/${id}`) route(); else location.hash = `#/case/${id}`;
}

// --------------------------------------------------------------- my reports
async function renderReports() {
  const list = cases();
  const codeInput = h("input", { id: "open-code", placeholder: "Paste a tracking code", autocomplete: "off", spellcheck: "false", "aria-label": "Tracking code" });
  view.replaceChildren(h("div", { class: "wrap page" },
    h("div", { class: "page-head" },
      h("div", {}, h("h1", { text: "My reports" }), h("p", { text: "Cases filed from this device. They update automatically." })),
      h("form", { class: "open-code", onsubmit: (e) => { e.preventDefault(); openWithCode(codeInput.value); } }, codeInput, h("button", { class: "btn" }, "Open"))),
    list.length
      ? h("ul", { class: "panel case-list", id: "case-list" }, list.map((c) =>
          h("li", {}, h("a", { class: "case-row", href: `#/case/${c.id}` },
            h("div", { class: "media thumb", id: `t-${c.id}` }),
            h("div", {}, h("b", { text: c.title }), h("div", { class: "meta", id: `m-${c.id}`, text: `Filed ${ago(c.created)}` })),
            h("span", { id: `s-${c.id}`, class: "badge badge-plain", text: "…" }),
            h("span", { class: "btn btn-sm", "aria-hidden": "true" }, "Open")))))
      : h("div", { class: "panel empty" },
          h("h3", { text: "No reports yet" }),
          h("p", { text: "When you report a lost or found item, it shows up here." }),
          h("a", { class: "btn btn-primary", href: "#/report" }, "Report an item"))));
  focusHeading();

  await Promise.all(list.map(async (c) => {
    try {
      const d = await api(`/api/reports/${encodeURIComponent(c.id)}`, { token: c.token });
      const stage = stageOf(d);
      const name = STAGES[d.report.kind][stage];
      const tone = stage >= 2 ? "badge-green" : stage === 1 ? "badge-amber" : "";
      const badge = $(`#s-${c.id}`);
      badge.className = `badge ${tone}`;
      badge.textContent = name;
      $(`#m-${c.id}`).textContent = `${d.report.kind === "lost" ? "Lost" : "Found"} at ${d.report.zone} · ${ago(d.report.created_at)} · ${d.matches.length} ${d.matches.length === 1 ? "match" : "matches"}`;
      $(`#t-${c.id}`).replaceWith(media(d.report, "thumb"));
      if (c.title !== d.report.attributes.title) saveCase({ ...c, title: d.report.attributes.title, kind: d.report.kind });
    } catch (err) {
      const badge = $(`#s-${c.id}`);
      if (badge) { badge.className = "badge badge-red"; badge.textContent = err.status === 403 || err.status === 404 ? "Unavailable" : "Offline"; }
    }
  }));
}

// -------------------------------------------------------------------- about
function renderAbout() {
  const agents = [
    ["Intake", "Reads the photo and description (any language), extracts category, colour, brand and features in English, and builds a semantic fingerprint.", "Gemini on Vertex AI, gemini-embedding-001"],
    ["Matcher", "Scores every open counterpart report on category, attributes, meaning, time and campus distance, and explains each score.", "Deterministic scoring"],
    ["Detective", "Compares the top candidates side by side, photos included, and confirms or rules out look-alikes.", "Gemini, multimodal"],
    ["Notifier", "Tells the owner and the finder when something changes.", "Firestore"],
    ["Verifier", "Asks two questions only the owner can answer, based on the finder's private note, and grades the answers by meaning.", "Gemini"],
    ["Coordinator", "Runs the pipeline, issues a one-time pickup code and closes the case on handover.", "Cloud Run"],
  ];
  view.replaceChildren(h("div", { class: "narrow page" },
    h("div", { class: "page-head" }, h("div", {}, h("h1", { text: "How it works" }), h("p", { text: "What happens to a report after you submit it, and who can see what." }))),
    h("div", { class: "prose" },
      h("ol", { class: "how" },
        h("li", {}, h("div", {}, h("b", { text: "Report it. " }), "Say what it is, where and roughly when. Add a photo if you have one. If you're handing something in, add one detail only the owner would know, like what's on the lock screen.")),
        h("li", {}, h("div", {}, h("b", { text: "It's checked against everything open. " }), "Each report is compared with every open report of the other kind: category, colour, brand, wording, time and how far apart the places are. The closest few are then compared side by side, photos included.")),
        h("li", {}, h("div", {}, h("b", { text: "Prove it's yours. " }), "The person claiming it answers two questions about the finder's private detail. Three wrong attempts lock the claim.")),
        h("li", {}, h("div", {}, h("b", { text: "Collect it. " }), "Once verified, the owner gets a six-character pickup code. The finder types it in when handing the item over, and both reports close."))),
      h("h2", { text: "What each step does" }),
      h("table", { class: "agents-table" },
        h("thead", {}, h("tr", {}, h("th", { text: "Agent" }), h("th", { text: "What it does" }), h("th", { text: "Built with" }))),
        h("tbody", {}, agents.map(([a, b, c]) => h("tr", {}, h("td", {}, h("b", { text: a })), h("td", { text: b }), h("td", { class: "muted", text: c }))))),
      h("h2", { text: "Privacy and safety" }),
      h("p", { text: "Private details, contact names and tracking codes are never shown publicly. Tracking codes are stored only as hashes. Photos live in a private bucket. Claims are rate limited and lock after three failed attempts. If the AI is unavailable, every step falls back to rule-based logic, so the service keeps working." }),
      h("p", {}, h("a", { class: "btn btn-primary", href: "#/report" }, "Report an item")))));
  focusHeading();
}

// --------------------------------------------------------------------- init
async function init() {
  $("#verify-form").addEventListener("submit", submitAnswers);
  for (const id of ["#verify-cancel", "#verify-close"]) $(id).addEventListener("click", () => $("#verify-dialog").close());
  $("#item-dialog").addEventListener("click", (e) => { if (e.target === e.currentTarget) e.currentTarget.close(); });
  updateNavCount();
  try {
    state.meta = await api("/api/meta");
    $("#ai-status").textContent = state.meta.ai_enabled ? "Matching service: normal" : "Matching service: basic mode";
  } catch { $("#ai-status").textContent = "Status unavailable"; }
  window.addEventListener("hashchange", route);
  route();
}

init();
