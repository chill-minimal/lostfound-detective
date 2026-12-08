// Entry point: wires global listeners, loads server metadata and the signed-in user, then routes.

import { loadMe } from "./admin.js?v=19";
import { renderAccount } from "./auth.js?v=19";
import { submitAnswers } from "./case.js?v=19";
import { updateNavCount } from "./cases-store.js?v=19";
import { $, api, state } from "./core.js?v=19";
import { route } from "./router.js?v=19";

async function init() {
  $("#verify-form").addEventListener("submit", submitAnswers);
  for (const id of ["#verify-cancel", "#verify-close"]) $(id).addEventListener("click", () => $("#verify-dialog").close());
  $("#item-dialog").addEventListener("click", (e) => { if (e.target === e.currentTarget) e.currentTarget.close(); });
  updateNavCount();
  try {
    state.meta = await api("/api/meta");
    $("#ai-status").textContent = state.meta.ai_enabled ? "Matching online" : "Matching in basic mode";
  } catch { $("#ai-status").textContent = "Status unavailable"; }
  await loadMe();
  renderAccount();
  window.addEventListener("hashchange", route);
  route();
}

init();
