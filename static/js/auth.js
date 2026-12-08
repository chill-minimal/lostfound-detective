// Google Sign-In (optional): loads Google Identity Services only when the server enables it.
/* global google -- provided by the Google Identity Services script, loaded on demand */

import { isAdmin, loadMe, testCodesNote } from "./admin.js?v=20";
import { $, $$, focusHeading, h, state, toast, view } from "./core.js?v=20";
import { route } from "./router.js?v=20";

// Google Identity Services gives us an ID token; the server verifies it on every request.
// The token lives in sessionStorage only (cleared when the tab closes).
export const AUTH_KEY = "lfd.session";
export const GSI_SRC = "https://accounts.google.com/gsi/client";
export let gsiReady = null;

export function readSession() {
  try {
    const s = JSON.parse(sessionStorage.getItem(AUTH_KEY) || "null");
    return s && s.exp * 1000 > Date.now() + 30000 ? s : null;
  } catch {
    return null;
  }
}
state.user = readSession();
export const signedIn = () => Boolean(state.user && state.user.exp * 1000 > Date.now() + 30000);
export const authEnabled = () => Boolean(state.meta.google_client_id);

export function decodeJwt(token) {
  const part = token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
  const bytes = Uint8Array.from(atob(part), (c) => c.charCodeAt(0));
  return JSON.parse(new TextDecoder().decode(bytes));
}

export function loadGsi() {
  if (!authEnabled()) return Promise.resolve(false);
  gsiReady ??= new Promise((resolve) => {
    const script = document.createElement("script");
    script.src = GSI_SRC;
    script.async = true;
    script.onload = () => {
      google.accounts.id.initialize({
        client_id: state.meta.google_client_id,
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

export function onCredential({ credential }) {
  const p = decodeJwt(credential);
  state.user = { token: credential, name: p.name || p.email, email: p.email, picture: p.picture || "", exp: p.exp };
  sessionStorage.setItem(AUTH_KEY, JSON.stringify(state.user));
  toast(`Signed in as ${state.user.name}`);
  loadMe().then(() => route());
}

export function signOut() {
  if (window.google?.accounts) google.accounts.id.disableAutoSelect();
  state.user = null;
  state.me = null;
  sessionStorage.removeItem(AUTH_KEY);
  renderAccount();
  toast("Signed out");
  route();
}

/** Mount Google's own "Sign in with Google" button into `host`. */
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

export function accountChip(compact = false) {
  const u = state.user;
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
