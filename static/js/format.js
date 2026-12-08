// Pure formatting and state helpers. No DOM access, so they are unit-tested in Node (tests/js).

/**
 * A readable message from an API error body (a string, or FastAPI's validation list).
 * @param {{ detail?: string | { loc?: (string | number)[], msg: string }[] }} data
 * @returns {string}
 */
export function readError(data) {
  if (typeof data.detail === "string") return data.detail;
  if (Array.isArray(data.detail) && data.detail[0]) {
    const loc = data.detail[0].loc || [];
    const field = String(loc[loc.length - 1] || "").replace(/_/g, " ");
    return `${field ? `${field[0].toUpperCase()}${field.slice(1)}: ` : ""}${data.detail[0].msg}`;
  }
  return "";
}

/** @param {string} s snake_case value @returns {string} sentence-case label */
export const label = (s) => s.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());
/** @param {number} n score from 0 to 1 @returns {number} whole percentage */
export const pct = (n) => Math.round(n * 100);

/**
 * How long ago a timestamp was, in plain words.
 * @param {string} iso
 * @returns {string}
 */
export function ago(iso) {
  const mins = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins} min ago`;
  const hours = Math.round(mins / 60);
  if (hours < 24) return `${hours} h ago`;
  const days = Math.round(hours / 24);
  return days === 1 ? "yesterday" : `${days} days ago`;
}

/** @param {string} id report ID @returns {string} short reference such as LF-7K2QX */
export const ref = (id) =>
  `LF-${id
    .slice(-5)
    .toUpperCase()
    .replace(/[^A-Z0-9]/g, "X")}`;
/** @param {string} iso @returns {string} date and time for India */
export const stamp = (iso) =>
  new Date(iso).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
/** @param {number} ms @returns {string} duration such as 420 ms or 1.5 s */
export const fmtMs = (ms) => (ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`);

/** @type {Record<string, string[]>} progress labels for each report kind */
export const STAGES = {
  lost: ["Reported", "Match found", "Ownership verified", "Returned"],
  found: ["Reported", "Possible owner", "Owner verified", "Handed over"],
};

/**
 * Progress stage of a case: 0 reported, 1 match found, 2 verified, 3 returned.
 * @param {{ report: { status: string }, matches: { status: string }[] }} data
 * @returns {number}
 */
export function stageOf(data) {
  if (data.report.status === "resolved") return 3;
  if (data.matches.some((m) => m.status === "verified" || m.status === "returned")) return 2;
  if (data.matches.length) return 1;
  return 0;
}

/**
 * A date formatted for a datetime-local input, in local time.
 * @param {Date | string | number} date
 * @returns {string}
 */
export function localInput(date) {
  const d = new Date(date);
  d.setMinutes(d.getMinutes() - d.getTimezoneOffset());
  return d.toISOString().slice(0, 16);
}

/**
 * The message of a caught error, whatever was thrown.
 * @param {unknown} err
 * @returns {string}
 */
export function errorMessage(err) {
  return err instanceof Error ? errorMessage(err) : String(err);
}
