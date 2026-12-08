// Google Sign-In (optional): loads Google Identity Services only when the server enables it.

import { isAdmin, loadMe, testCodesNote } from "./admin.js";
import { $, $$, focusHeading, h, state, toast, view } from "./core.js";
import { route } from "./router.js";

// Google Identity Services gives us an ID token; the server verifies it on every request.
// The token lives in sessionStorage only (cleared when the tab closes).
export const AUTH_KEY = "lfd.session";
export const GSI_SRC = "https://accounts.google.com/gsi/client";
/** @type {Promise<boolean> | null} */
export let gsiReady = null;

/**
 * The saved Google session, if it has not expired.
 * @returns {import("./types.js").Session | null}
 */
export function readSession() {
  try {
    const s = JSON.parse(sessionStorage.getItem(AUTH_KEY) || "null");
    return s && s.exp * 1000 > Date.now() + 30000 ? s : null;
  } catch {
    return null;
  }
}
state.user = readSession();
/** True while a Google ID token is held and has more than 30 s left. */
export const signedIn = () => Boolean(state.user && state.user.exp * 1000 > Date.now() + 30000);
/** True when the server has Google Sign-In switched on. */
export const authEnabled = () => Boolean(state.meta.google_client_id);

/**
 * Read a JWT's claims for display only. The server verifies the signature on every request.
 * @param {string} token
 * @returns {{ name?: string, email: string, picture?: string, exp: number }}
 */
export function decodeJwt(token) {
  const part = token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
  const bytes = Uint8Array.from(atob(part), (c) => c.charCodeAt(0));
  return JSON.parse(new TextDecoder().decode(bytes));
}

/**
 * Load Google Identity Services once, on demand.
 * @returns {Promise<boolean>} whether it loaded
 */
export function loadGsi() {
  if (!authEnabled()) return Promise.resolve(false);
  gsiReady ??= new Promise((resolve) => {
    const script = document.createElement("script");
    script.src = GSI_SRC;
    script.async = true;
    script.onload = () => {
      google.accounts.id.initialize({
        client_id: state.meta.google_client_id || "",
        callback: onCredential,
        auto_select: true,
        cancel_on_tap_outside: true,
        context: "signin",
        ux_mode: "popup",
      });
      resolve(true);
    };
    script.onerror = () => resolve(false);
    document.head.append(script);
  });
  return gsiReady;
}

/**
 * Google hands back an ID token: keep it for this tab, load the membership, re-render.
 * @param {google.accounts.id.CredentialResponse} response
 */
export function onCredential({ credential }) {
  const p = decodeJwt(credential);
  state.user = { token: credential, name: p.name || p.email, email: p.email, picture: p.picture || "", exp: p.exp };
  sessionStorage.setItem(AUTH_KEY, JSON.stringify(state.user));
  toast(`Signed in as ${state.user.name}`);
  loadMe().then(() => route());
}

/** Forget the session and return to the signed-out view. */
export function signOut() {
  window.google?.accounts.id.disableAutoSelect();
  state.user = null;
  state.me = null;
  sessionStorage.removeItem(AUTH_KEY);
  renderAccount();
  toast("Signed out");
  route();
}

/** Mount Google's own "Sign in with Google" button into `host`. */
/**
 * @param {HTMLElement} host
 * @param {number} [width]
 */
export async function signInButton(host, width = 240) {
  host.replaceChildren(h("span", { class: "hint", text: "Loading sign-in…" }));
  if (!(await loadGsi())) {
    host.replaceChildren(h("span", { class: "hint", text: "Google sign-in couldn't load. Check your connection." }));
    return;
  }
  host.replaceChildren();
  google.accounts.id.renderButton(host, {
    theme: "filled_black",
    size: "large",
    shape: "rectangular",
    text: "signin_with",
    width,
  });
}

/**
 * The signed-in user's avatar, name, college and a sign-out button.
 * @param {boolean} [compact]
 */
export function accountChip(compact = false) {
  const u = state.user;
  if (!u) return h("div");
  return h(
    "div",
    { class: `account${compact ? " is-compact" : ""}` },
    u.picture
      ? h("img", { src: u.picture, alt: "", referrerpolicy: "no-referrer", width: "32", height: "32" })
      : h("span", { class: "avatar", text: u.name[0] }),
    h(
      "div",
      { class: "account-text" },
      h("b", { text: u.name }),
      h("span", {
        text: state.me?.college ? `${state.me.college.name}${state.me.role === "admin" ? " · admin" : ""}` : u.email,
      }),
    ),
    h("button", { type: "button", class: "btn-link", onclick: signOut }, "Sign out"),
  );
}

/** Refresh the account area in the side rail and the admin links. */
export function renderAccount() {
  for (const link of $$('[data-nav="admin"]')) link.hidden = !isAdmin();
  const host = $("#rail-user");
  if (!host) return;
  if (!authEnabled()) {
    host.replaceChildren();
    return;
  }
  if (signedIn()) host.replaceChildren(accountChip());
  else signInButton(host, 214);
}

/**
 * A screen asking the user to sign in (or explaining that sign-in is off on this deployment).
 * @param {string} title
 * @param {string} why
 */
export function signInGate(title, why) {
  if (!authEnabled()) {
    // Sign-in is switched off on this deployment (open demo mode): say so plainly.
    view.replaceChildren(
      h(
        "div",
        { class: "narrow page" },
        h(
          "div",
          { class: "panel panel-pad gate" },
          h("h1", { text: title }),
          h("p", {
            class: "muted",
            text: "Google sign-in is switched off on this demo deployment so anyone can try the app without an account. Everything else works: report items, see matches, verify ownership and hand items over.",
          }),
          h(
            "p",
            { class: "hint" },
            "The admin endpoints are documented in the ",
            h("a", { href: "/api/docs" }, "API reference"),
            ".",
          ),
          testCodesNote(),
        ),
      ),
    );
    focusHeading();
    return;
  }
  const slot = h("div", { class: "gate-button" });
  view.replaceChildren(
    h(
      "div",
      { class: "narrow page" },
      h(
        "div",
        { class: "panel panel-pad gate" },
        h("h1", { text: title }),
        h("p", { class: "muted", text: why }),
        slot,
        h("p", { class: "hint", text: "We only use your name and email. Other students never see them." }),
        testCodesNote(),
      ),
    ),
  );
  signInButton(slot);
  focusHeading();
}
