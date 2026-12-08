// Report form fields: labelled inputs, the photo picker (shrunk in the browser) and step validation.

import { $, $$, h, svg, toast } from "./core.js";
import { errorMessage } from "./format.js";

/**
 * A labelled form field, with an optional hint linked through aria-describedby.
 * @param {string} id
 * @param {string} text label text
 * @param {HTMLElement} control
 * @param {string | Node | null} [hint] text or a small element (e.g. a privacy note)
 * @param {boolean} [required]
 */
export function field(id, text, control, hint, required = false) {
  const hintId = hint ? `${id}-hint` : null;
  if (hintId && !control.getAttribute("aria-describedby")) control.setAttribute("aria-describedby", hintId);
  return h(
    "div",
    { class: "field" },
    h(
      "label",
      { for: id },
      text,
      required
        ? h("span", { class: "req", "aria-hidden": "true", text: "*" })
        : h("span", { class: "opt", text: " (optional)" }),
    ),
    control,
    hint ? h("p", { class: "hint", id: hintId }, hint) : null,
  );
}

/**
 * The optional photo picker with a live preview.
 * @param {import("./types.js").Draft} draft
 * @returns {HTMLElement}
 */
export function photoPicker(draft) {
  const preview = h(
    "div",
    { class: "drop-preview" },
    draft.file
      ? h("img", { src: URL.createObjectURL(draft.file), alt: "Preview of the selected photo" })
      : svg(
          "svg",
          { viewBox: "0 0 24 24", "aria-hidden": "true" },
          svg("path", { d: "M4 7h3l2-3h6l2 3h3v13H4z" }),
          svg("circle", { cx: 12, cy: 13, r: 3.5 }),
        ),
  );
  const text = h(
    "div",
    { class: "drop-text" },
    h("b", { text: draft.file ? "Photo added" : "Add a photo" }),
    h("span", {
      text: draft.file ? `${draft.file.name} (select to change)` : "Optional. A clear photo makes a match more likely.",
    }),
  );
  const input = h("input", {
    type: "file",
    id: "photo",
    accept: "image/jpeg,image/png,image/webp",
    "aria-label": "Photo of the item (optional)",
    onchange: async (/** @type {import("./types.js").UiEvent} */ e) => {
      const file = e.target.files?.[0];
      if (!file) return;
      try {
        draft.file = await shrinkImage(file);
        const holder = input.closest(".drop");
        holder?.replaceWith(photoPicker(draft));
      } catch (err) {
        toast(errorMessage(err));
      }
    },
  });
  const drop = h("label", { class: "drop" }, input, preview, text);
  ["dragenter", "dragover"].forEach((t) => drop.addEventListener(t, () => drop.classList.add("is-drag")));
  ["dragleave", "drop"].forEach((t) => drop.addEventListener(t, () => drop.classList.remove("is-drag")));
  return drop;
}

/** Downscale big photos in the browser: faster uploads, smaller storage, same AI accuracy. */
/**
 * Downscale large photos in the browser (max side 1600 px, JPEG) before upload.
 * @param {File} file
 * @returns {Promise<File>}
 */
export async function shrinkImage(file) {
  if (!["image/jpeg", "image/png", "image/webp"].includes(file.type))
    throw new Error("Please choose a JPEG, PNG or WebP photo.");
  const bitmap = await createImageBitmap(file).catch(() => null);
  if (!bitmap) throw new Error("That photo couldn't be read. Try another one.");
  const maxSide = 1600;
  if (file.size < 1.5 * 1024 * 1024 && Math.max(bitmap.width, bitmap.height) <= maxSide) return file;
  const scale = Math.min(1, maxSide / Math.max(bitmap.width, bitmap.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(bitmap.width * scale);
  canvas.height = Math.round(bitmap.height * scale);
  canvas.getContext("2d")?.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  /** @type {Blob | null} */
  const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.85));
  if (!blob || blob.size > 5 * 1024 * 1024) throw new Error("That photo is too large. Try a smaller one.");
  return new File([blob], file.name.replace(/\.\w+$/, ".jpg"), { type: "image/jpeg" });
}

/**
 * Check the visible step; mark invalid fields and focus the first one.
 * @param {HTMLElement} form
 * @param {HTMLElement} error
 * @param {import("./types.js").Draft} draft
 * @returns {boolean}
 */
export function validateStep(form, error, draft) {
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
    error.textContent =
      first.id === "when" && first.checkValidity() ? "The date can't be in the future." : `Please complete “${name}”.`;
    error.hidden = false;
    first.setAttribute("aria-invalid", "true");
    first.focus();
    return false;
  }
  return true;
}
