// Entry point: wires global listeners, loads server metadata and the signed-in user, then routes.

import { loadMe } from "./admin.js";
import { renderAccount } from "./auth.js";
import { submitAnswers } from "./case-match.js";
import { updateNavCount } from "./cases-store.js";
import { $, api, state } from "./core.js";
import { route } from "./router.js";

async function init() {
  $("#verify-form").addEventListener("submit", submitAnswers);
  for (const id of ["#verify-cancel", "#verify-close"])
    $(id).addEventListener("click", () => $("#verify-dialog").close());
  const itemDialog = $("#item-dialog");
  // A click on the backdrop (the dialog itself, not its content) closes it.
  itemDialog.addEventListener("click", (e) => {
    if (e.target === itemDialog) itemDialog.close();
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
