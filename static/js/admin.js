// Colleges: the join screen, test codes for judges, and the admin page with filters.

import { renderAccount, signInGate, signedIn } from "./auth.js";
import { $, api, busy, focusHeading, h, state, toast, view } from "./core.js";
import { debouncedSearch, filterSelect, messageRow, reportRows, reportsTable } from "./admin-table.js";
import { errorMessage } from "./format.js";
import { route } from "./router.js";

export const TEST_CODES = { student: "DEMO2026", admin: "DEMOADMIN" };
/** True for super admins and college admins. */
export const isAdmin = () => Boolean(state.me && (state.me.super_admin || state.me.role === "admin"));

/** Load the signed-in user's profile and college membership. */
export async function loadMe() {
  if (!signedIn()) {
    state.me = null;
    return null;
  }
  try {
    state.me = await api("/api/me");
  } catch {
    state.me = null;
  }
  renderAccount();
  return state.me;
}

/** The public test-college codes, shown to judges and testers. */
export function testCodesNote() {
  return h(
    "div",
    { class: "test-codes" },
    h("p", { class: "eyebrow", text: "Judging or testing?" }),
    h(
      "p",
      {},
      "Use the test college. Student code ",
      h("code", { text: TEST_CODES.student }),
      ". College admin code ",
      h("code", { text: TEST_CODES.admin }),
      " (opens the Admin page for the test college).",
    ),
  );
}

/** Ask a signed-in user for their college code. */
export function renderJoin() {
  const input = h("input", {
    id: "college-code",
    required: true,
    minlength: "4",
    maxlength: "40",
    autocomplete: "off",
    spellcheck: "false",
    placeholder: "e.g. DEMO2026",
    style: "text-transform:uppercase;font-family:var(--mono);letter-spacing:.08em",
  });
  const error = h("p", { class: "form-error", role: "alert", hidden: true });
  const button = h(
    "button",
    { class: "btn btn-gold btn-lg", type: "submit" },
    h("span", { class: "spinner", "aria-hidden": "true" }),
    h("span", { text: "Join college" }),
  );
  view.replaceChildren(
    h(
      "div",
      { class: "narrow page" },
      h(
        "div",
        { class: "panel panel-pad gate" },
        h("p", { class: "eyebrow", text: `Signed in as ${state.user?.email}` }),
        h("h1", { text: "Enter your college code" }),
        h("p", {
          class: "muted",
          text: "Your reports, matches and the campus map are shared only with people from your college. Your college admin gives you the code.",
        }),
        h(
          "form",
          {
            class: "join-form",
            onsubmit: async (/** @type {import("./types.js").UiEvent} */ e) => {
              e.preventDefault();
              error.hidden = true;
              busy(button, true);
              try {
                /** @type {import("./types.js").Me} */
                const me = await api("/api/me/college", { method: "POST", json: { code: input.value.trim() } });
                state.me = me;
                renderAccount();
                toast(`Joined ${me.college?.name}`);
                location.hash = me.role === "admin" ? "#/admin" : "#/";
                route();
              } catch (err) {
                error.textContent = errorMessage(err);
                error.hidden = false;
              } finally {
                busy(button, false);
              }
            },
          },
          h("label", { for: "college-code", text: "College code" }),
          input,
          error,
          button,
        ),
        testCodesNote(),
      ),
    ),
  );
  input.focus();
}

/** Admin page: every report in the admin's college (or all colleges), with filters. */
export async function renderAdmin() {
  if (!signedIn())
    return signInGate("Sign in to open the admin page", "The admin page is for college admins and super admins.");
  if (!state.me) await loadMe();
  if (!isAdmin()) {
    view.replaceChildren(
      h(
        "div",
        { class: "narrow page" },
        h(
          "div",
          { class: "panel empty" },
          h("h1", { text: "Admins only" }),
          h("p", { text: "Join a college with its admin code to see every report filed there." }),
          testCodesNote(),
        ),
      ),
    );
    return focusHeading();
  }
  const me = state.me;
  if (!me) return;
  const f = (state.adminFilters ??= { college_id: "", kind: "", status: "", q: "" });
  /** @param {"college_id" | "kind" | "status" | "q"} key */
  const setFilter = (key) => (/** @type {string} */ value) => {
    f[key] = value;
    loadRows();
  };
  const collegeSelect = filterSelect("College", [], f.college_id, setFilter("college_id"));
  collegeSelect.disabled = !me.super_admin;
  const tools = h(
    "div",
    { class: "admin-tools" },
    debouncedSearch(f.q, setFilter("q")),
    collegeSelect,
    filterSelect(
      "Type",
      [
        ["", "Lost and found"],
        ["lost", "Lost"],
        ["found", "Found"],
      ],
      f.kind,
      setFilter("kind"),
    ),
    filterSelect(
      "Status",
      [
        ["", "Any status"],
        ["open", "Open"],
        ["matched", "Verified, awaiting pickup"],
        ["resolved", "Returned"],
      ],
      f.status,
      setFilter("status"),
    ),
  );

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
          h("p", {
            class: "eyebrow",
            text: me.super_admin ? "Super admin" : `College admin · ${me.college?.name || ""}`,
          }),
          h("h1", { text: "All reports" }),
          h("p", { id: "admin-count", text: "Loading…" }),
        ),
      ),
      me.super_admin ? collegesPanel() : null,
      tools,
      reportsTable(),
    ),
  );
  focusHeading();
  await loadCollegeOptions(collegeSelect, me.super_admin, f.college_id);
  loadRows();

  async function loadRows() {
    const tbody = $("#admin-rows");
    if (!tbody) return;
    try {
      /** @type {import("./types.js").AdminRow[]} */
      const rows = await api(`/api/admin/reports?${new URLSearchParams(Object.entries(f).filter(([, v]) => v))}`);
      $("#admin-count").textContent = `${rows.length} ${rows.length === 1 ? "report" : "reports"}`;
      tbody.replaceChildren(...reportRows(rows));
    } catch (err) {
      tbody.replaceChildren(messageRow(errorMessage(err)));
    }
  }
}

/**
 * Fill the college filter (super admins also get "All colleges" and the colleges panel).
 * @param {import("./types.js").El} select
 * @param {boolean} isSuper
 * @param {string} selected
 */
async function loadCollegeOptions(select, isSuper, selected) {
  try {
    /** @type {import("./types.js").College[]} */
    const list = await api("/api/admin/colleges");
    const options = list.map((c) => h("option", { value: c.id, text: `${c.name} (${c.code})` }));
    if (isSuper) options.unshift(h("option", { value: "", text: "All colleges" }));
    select.replaceChildren(...options);
    select.value = selected;
    if (isSuper) paintColleges(list);
  } catch (err) {
    toast(errorMessage(err));
  }
}

/** Super admins: create a college and see its codes. */
export function collegesPanel() {
  const name = h("input", {
    id: "c-name",
    required: true,
    minlength: "2",
    maxlength: "80",
    placeholder: "College name",
  });
  const code = h("input", {
    id: "c-code",
    required: true,
    minlength: "4",
    maxlength: "20",
    pattern: "[A-Za-z0-9-]+",
    placeholder: "Student code, e.g. NIAT-KKH",
  });
  const result = h("div", { id: "c-result" });
  return h(
    "section",
    { class: "panel panel-pad colleges", "aria-labelledby": "colleges-title" },
    h(
      "div",
      { class: "colleges-head" },
      h("h2", { id: "colleges-title", class: "label", text: "Colleges" }),
      h(
        "form",
        {
          class: "college-form",
          onsubmit: async (/** @type {import("./types.js").UiEvent} */ e) => {
            e.preventDefault();
            const button = e.currentTarget.querySelector("button");
            busy(button, true);
            try {
              const created = await api("/api/admin/colleges", {
                method: "POST",
                json: { name: name.value.trim(), code: code.value.trim().toUpperCase() },
              });
              result.replaceChildren(
                h(
                  "div",
                  { class: "callout callout-green" },
                  h("b", { text: `${created.college.name} created. ` }),
                  "Student code ",
                  h("code", { text: created.college.code }),
                  ". Admin code ",
                  h("code", { text: created.admin_code }),
                  " (shown only once, copy it now).",
                ),
              );
              name.value = "";
              code.value = "";
              renderAdmin();
            } catch (err) {
              toast(errorMessage(err));
            } finally {
              busy(button, false);
            }
          },
        },
        name,
        code,
        h(
          "button",
          { class: "btn btn-gold" },
          h("span", { class: "spinner", "aria-hidden": "true" }),
          h("span", { text: "Create college" }),
        ),
      ),
    ),
    result,
    h("ul", { class: "college-list", id: "college-list" }),
  );
}

/**
 * List the colleges in the super-admin panel.
 * @param {import("./types.js").College[]} list
 */
export function paintColleges(list) {
  $("#college-list")?.replaceChildren(
    ...list.map((c) => h("li", {}, h("b", { text: c.name }), h("code", { text: c.code }))),
  );
}
