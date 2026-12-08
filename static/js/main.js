// Entry point: wires global listeners, loads server metadata and the signed-in user, then routes.

import { loadMe } from "./admin.js?v=20";
import { renderAccount } from "./auth.js?v=20";
import { submitAnswers } from "./case-match.js?v=20";
import { updateNavCount } from "./cases-store.js?v=20";
import { $, api, state } from "./core.js?v=20";
import { route } from "./router.js?v=20";

async function init() {
  $("#verify-form").addEventListener("submit", submitAnswers);
  for (const id of ["#verify-cancel", "#verify-close"])
    $(id).addEventListener("click", () => $("#verify-dialog").close());
  $("#item-dialog").addEventListener("click", (e) => {
    if (e.target === e.currentTarget) e.currentTarget.close();
  });
  updateNavCount();
  try {
    state.meta = await api("/api/meta");
    $("#ai-status").textContent = state.meta.ai_enabled ? "Matching online" : "Matching in basic mode";
  } catch {
    $("#ai-status").textContent = "Status unavailable";
  }
  await loadMe();
  renderAccount();
  window.addEventListener("hashchange", route);
  route();
}

init();
