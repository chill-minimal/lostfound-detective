// Hash router: maps #/paths to screens, marks the active nav item and moves focus for screen readers.

import { renderAbout } from "./about.js";
import { renderAdmin, renderJoin } from "./admin.js";
import { signedIn } from "./auth.js";
import { renderCase } from "./case.js";
import { $, $$, state, view } from "./core.js";
import { renderExplore } from "./explore.js";
import { renderReports } from "./my-cases.js";
import { renderReport } from "./report.js";

/**
 * Each route: pattern for the hash, the nav item it highlights, and the screen renderer.
 * @type {[RegExp, string, (...args: any[]) => unknown][]}
 */
const ROUTES = [
  [/^#?\/?$/, "explore", renderExplore],
  [/^#\/report$/, "report", renderReport],
  [/^#\/case\/([\w-]+)$/, "reports", renderCase],
  [/^#\/reports$/, "reports", renderReports],
  [/^#\/about$/, "about", renderAbout],
  [/^#\/admin$/, "admin", renderAdmin],
];

/** Render the screen for the current hash and update navigation, title and focus. */
export async function route() {
  if (state.poll) clearInterval(state.poll);
  state.campus?.destroy();
  state.campus = null;
  const [path, query = ""] = (location.hash || "#/").split("?");
  const params = new URLSearchParams(query);
  const found = ROUTES.find(([re]) => re.test(path)) || ROUTES[0];
  const [re, nav, render] = found;
  const args = path.match(re)?.slice(1) || [];
  $("#main").dataset.screen = nav;
  for (const a of $$(".rail-nav a, .tabbar a")) {
    if (a.dataset.nav === nav) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  }
  $("#main").scrollTo(0, 0);
  if (signedIn() && state.me && !state.me.college && !state.me.super_admin && nav !== "about") {
    renderJoin();
    return;
  }
  await render(...args, params);
  const heading = $("h1", view);
  document.title = heading ? `${heading.textContent} · Lost & Found Detective` : "Lost & Found Detective";
}
