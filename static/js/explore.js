// Explore: the 3D campus, the found-items sheet with search and filters, and the item preview.

import { authEnabled } from "./auth.js";
import { $, $$, api, focusHeading, h, media, state, svg, view } from "./core.js";
import { label, ref, stamp } from "./format.js";

/** The WebGL campus bundle, loaded only when Explore opens (cache-busted per release). */
const CAMPUS_BUNDLE = "../campus3d.js?v=21";

/** @type {string[][]} campus roads drawn between zones */
export const ROADS = [
  ["Main Gate", "Admin Block"],
  ["Admin Block", "Library"],
  ["Library", "Academic Block A"],
  ["Academic Block A", "Academic Block B"],
  ["Academic Block B", "Labs Block"],
  ["Library", "Canteen"],
  ["Canteen", "Auditorium"],
  ["Auditorium", "Parking"],
  ["Parking", "Main Gate"],
  ["Main Gate", "Bus Stop"],
  ["Labs Block", "Sports Ground"],
  ["Sports Ground", "Girls Hostel"],
  ["Academic Block B", "Boys Hostel"],
];

/**
 * Move the results sheet between its peek, half and full positions.
 * @param {string} stateName
 */
export function setSheet(stateName) {
  const sheet = $("#sheet");
  if (!sheet) return;
  sheet.dataset.state = stateName;
  $(".sheet-handle", sheet)?.setAttribute("aria-expanded", String(stateName === "full"));
}

/** The Explore screen: 3D campus plus the searchable list of found items. */
export async function renderExplore() {
  view.replaceChildren(
    h(
      "div",
      { class: "explore" },
      h("div", { class: "c3d", id: "c3d" }),
      h(
        "div",
        { class: "hud", "aria-live": "polite" },
        h("div", { class: "hud-stats", id: "hud-stats" }),
        h("p", { class: "hud-hint", text: "Drag to turn the campus. Tap a block to see what was found there." }),
      ),
      h(
        "section",
        { class: "sheet", id: "sheet", "data-state": "peek", "aria-labelledby": "sheet-title" },
        h(
          "button",
          {
            type: "button",
            class: "sheet-handle",
            "aria-label": "Expand list",
            "aria-expanded": "false",
            onclick: () => setSheet($("#sheet").dataset.state === "full" ? "peek" : "full"),
          },
          h("span"),
        ),
        h(
          "div",
          { class: "sheet-head" },
          h(
            "div",
            {},
            h("h1", { id: "sheet-title", text: "Found items" }),
            h("p", {
              class: "sheet-college",
              text: state.me?.college
                ? state.me.college.name
                : authEnabled()
                  ? "Demo campus · sign in with your college code to see yours"
                  : "Demo campus · open to everyone",
            }),
            h("p", { class: "sheet-sub", id: "results-label", role: "status", text: "Loading…" }),
          ),
          h("a", { class: "btn btn-sm btn-primary", href: "#/report?kind=lost" }, "Lost something?"),
        ),
        h(
          "div",
          { class: "sheet-tools" },
          h(
            "div",
            { class: "search" },
            svg(
              "svg",
              { viewBox: "0 0 24 24", "aria-hidden": "true" },
              svg("circle", { cx: 11, cy: 11, r: 7 }),
              svg("path", { d: "m20 20-3.5-3.5" }),
            ),
            h("label", { for: "q", class: "sr-only", text: "Search" }),
            h("input", {
              id: "q",
              type: "search",
              placeholder: "Search items",
              maxlength: "60",
              value: state.filters.q,
              onfocus: () => setSheet("full"),
              oninput: (/** @type {Event & { target: HTMLInputElement }} */ e) => {
                state.filters.q = e.target.value;
                renderResults();
              },
            }),
          ),
          h("label", { for: "f-category", class: "sr-only", text: "Category" }),
          h("select", {
            id: "f-category",
            onchange: (/** @type {Event & { target: HTMLSelectElement }} */ e) => {
              state.filters.category = e.target.value;
              renderResults();
            },
          }),
        ),
        h("div", { class: "loc-strip", id: "hotspots", role: "group", "aria-label": "Filter by location" }),
        h(
          "div",
          { class: "sheet-list", id: "results" },
          Array.from({ length: 4 }, () => h("div", { class: "skeleton", style: "height:58px;margin:10px 0" })),
        ),
      ),
    ),
  );
  focusHeading();

  const [items, stats, insights] = await Promise.all([
    api("/api/board?kind=found").catch(() => null),
    api("/api/stats").catch(() => null),
    api("/api/insights").catch(() => null),
  ]);
  if (stats) {
    $("#hud-stats").replaceChildren(
      ...[
        [stats.found, "handed in"],
        [stats.returned, "returned"],
        [stats.lost, "reported lost"],
      ].map(([n, t]) => h("div", { class: "hud-stat" }, h("b", { text: String(n) }), h("span", { text: t }))),
    );
  }
  if (!items) {
    $("#results-label").textContent = "";
    $("#results").replaceChildren(
      h(
        "div",
        { class: "empty" },
        h("h3", { text: "The list didn't load" }),
        h("p", { text: "Check your connection and try again." }),
        h("button", { class: "btn", onclick: renderExplore }, "Try again"),
      ),
    );
    return;
  }
  state.items = items;
  state.insights = insights;
  drawCampus();
  renderResults();
}

/**
 * Found items that pass the search box, category and zone filters, in the chosen order.
 * @returns {import("./types.js").Report[]}
 */
export function filtered() {
  const { q, category, zone } = state.filters;
  const needle = q.trim().toLowerCase();
  return state.items
    .filter((it) => {
      if (category && it.attributes.category !== category) return false;
      if (zone && it.zone !== zone) return false;
      if (!needle) return true;
      const hay = `${it.attributes.title} ${it.description} ${it.attributes.keywords.join(" ")} ${it.attributes.color} ${it.attributes.brand} ${ref(it.id)}`;
      return hay.toLowerCase().includes(needle);
    })
    .sort((a, b) => Date.parse(b.occurred_at) - Date.parse(a.occurred_at));
}

/** Repaint the list, the category filter counts and the empty state. */
export function renderResults() {
  const { category, zone } = state.filters;
  const base = state.items;
  const byCat = (/** @type {string} */ c) =>
    base.filter((it) => it.attributes.category === c && (!zone || it.zone === zone)).length;
  const select = $("#f-category");
  select.replaceChildren(
    h("option", { value: "", text: "All types" }),
    ...state.meta.categories
      .filter((c) => byCat(c) > 0 || c === category)
      .map((c) => h("option", { value: c, text: `${label(c)} (${byCat(c)})` })),
  );
  select.value = category;

  const list = filtered();
  $("#results-label").textContent = zone ? `${list.length} at ${zone}` : `${list.length} waiting to be collected`;

  const box = $("#results");
  if (!list.length) {
    box.replaceChildren(
      h(
        "div",
        { class: "empty" },
        h("h3", { text: base.length ? "Nothing here yet" : "Nothing handed in yet" }),
        h("p", { text: "Report what you lost. You'll be told when a matching item is handed in." }),
        h("a", { class: "btn btn-primary", href: "#/report?kind=lost" }, "Report a lost item"),
      ),
    );
    return;
  }
  box.replaceChildren(
    ...list.map((it) =>
      h(
        "button",
        {
          type: "button",
          class: "item-row",
          onclick: () => openItem(it),
          "aria-label": `${it.attributes.title}, ${it.zone}, ${stamp(it.occurred_at)}`,
        },
        media(it, "thumb"),
        h(
          "span",
          { class: "li-main" },
          h("span", { class: "li-title", text: it.attributes.title }),
          h("span", { class: "li-sub", text: `${it.zone} · ${stamp(it.occurred_at)}` }),
        ),
        h("span", { class: "ref", text: ref(it.id) }),
      ),
    ),
  );
}

/**
 * Show one found item in the preview sheet.
 * @param {import("./types.js").Report} it
 */
export function openItem(it) {
  const dlg = $("#item-dialog");
  const a = it.attributes;
  dlg.replaceChildren(
    h(
      "div",
      { class: "dialog-body" },
      h("span", { class: "grabber", "aria-hidden": "true" }),
      h(
        "div",
        { class: "dialog-head" },
        h("div", {}, h("p", { class: "ref", text: ref(it.id) }), h("h2", { id: "item-dialog-title", text: a.title })),
        h("button", { class: "icon-btn", "aria-label": "Close", onclick: () => dlg.close() }, "×"),
      ),
      it.has_image ? media(it, "item-photo") : null,
      h("p", { class: "muted", text: it.description }),
      h(
        "dl",
        { class: "facts" },
        h("dt", { text: "Found at" }),
        h("dd", { text: it.zone }),
        h("dt", { text: "Handed in" }),
        h("dd", {
          text: new Date(it.occurred_at).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" }),
        }),
        h("dt", { text: "Type" }),
        h("dd", { text: label(a.category) }),
        a.color ? [h("dt", { text: "Colour" }), h("dd", { text: label(a.color) })] : null,
        a.brand ? [h("dt", { text: "Brand" }), h("dd", { text: a.brand.toUpperCase() })] : null,
        a.features.length ? [h("dt", { text: "Marks" }), h("dd", { text: a.features.join(", ") })] : null,
      ),
      h("p", {
        class: "hint",
        text: "To claim it, report it as lost in your own words. If it matches, you'll answer two questions about it before you can collect it.",
      }),
      h(
        "a",
        {
          class: "btn btn-gold btn-lg btn-block",
          href: `#/report?kind=lost&item=${encodeURIComponent(it.id)}`,
          onclick: () => dlg.close(),
        },
        "This is mine",
      ),
    ),
  );
  dlg.showModal();
}

/** Load the 3D campus once and refresh its per-zone counts. */
export async function drawCampus() {
  if (!state.insights) return;
  const zones = state.insights.zones;
  const rows = [...zones].filter((z) => z.found + z.lost).sort((a, b) => b.found + b.lost - (a.found + a.lost));
  $("#hotspots").replaceChildren(
    ...rows.map((z) =>
      h(
        "button",
        {
          type: "button",
          class: "loc-chip",
          "data-zone": z.name,
          "aria-pressed": String(state.filters.zone === z.name),
          onclick: () => setZone(state.filters.zone === z.name ? "" : z.name),
        },
        h("span", { text: z.name }),
        h("b", { text: String(z.found) }),
        z.lost ? h("i", { text: `${z.lost} lost` }) : null,
      ),
    ),
  );

  const host = $("#c3d");
  if (!host) return;
  try {
    if (!state.campus) {
      /** @type {import("./types.js").CampusModule} */
      const { createCampus } = await import(CAMPUS_BUNDLE);
      if (!$("#c3d")) return; // navigated away while loading
      state.campus = createCampus(host, {
        roads: ROADS,
        onSelect: (/** @type {string} */ name) => {
          setZone(name);
          setSheet("peek");
        },
      });
    }
    state.campus?.update(zones);
    state.campus?.setActive(state.filters.zone);
    host.classList.add("is-ready");
  } catch {
    host.classList.add("is-unavailable"); // no WebGL: the location chips still filter
  }
}

/**
 * Filter by campus zone (clicking the active zone clears the filter).
 * @param {string} name
 */
export function setZone(name) {
  state.filters.zone = name;
  state.campus?.setActive(name);
  for (const chip of $$("#hotspots .loc-chip")) chip.setAttribute("aria-pressed", String(chip.dataset.zone === name));
  renderResults();
}
