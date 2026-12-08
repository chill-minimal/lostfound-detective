// Unit tests for the browser's pure helpers, run with Node's built-in test runner (`npm test`).
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { STAGES, ago, fmtMs, label, localInput, pct, readError, ref, stageOf } from "../../static/js/format.js";

describe("readError", () => {
  it("returns a plain detail message", () => {
    assert.equal(readError({ detail: "Report not found." }), "Report not found.");
  });
  it("names the field of a validation error", () => {
    const data = { detail: [{ loc: ["body", "contact_name"], msg: "String should have at least 2 characters" }] };
    assert.equal(readError(data), "Contact name: String should have at least 2 characters");
  });
  it("is empty when there is nothing to show", () => {
    assert.equal(readError({}), "");
    assert.equal(readError({ detail: [] }), "");
  });
});

describe("formatting", () => {
  it("turns snake_case categories into labels", () => {
    assert.equal(label("id_card"), "Id card");
  });
  it("rounds scores to whole percentages", () => {
    assert.equal(pct(0.876), 88);
    assert.equal(pct(0), 0);
  });
  it("formats agent durations", () => {
    assert.equal(fmtMs(420), "420 ms");
    assert.equal(fmtMs(1530), "1.5 s");
  });
  it("builds short, safe reference codes", () => {
    assert.equal(ref("rep_abc12"), "LF-ABC12");
    assert.match(ref("rep_a-b_c"), /^LF-[A-Z0-9]{5}$/);
  });
  it("describes how long ago something happened", () => {
    const minutesAgo = (m) => new Date(Date.now() - m * 60000).toISOString();
    assert.equal(ago(minutesAgo(0)), "just now");
    assert.equal(ago(minutesAgo(5)), "5 min ago");
    assert.equal(ago(minutesAgo(180)), "3 h ago");
    assert.equal(ago(minutesAgo(60 * 24)), "yesterday");
    assert.equal(ago(minutesAgo(60 * 24 * 4)), "4 days ago");
  });
  it("formats dates for datetime-local inputs", () => {
    assert.match(localInput(new Date()), /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/);
  });
});

describe("case progress", () => {
  const report = (status) => ({ status });
  it("starts at Reported", () => {
    assert.equal(stageOf({ report: report("open"), matches: [] }), 0);
  });
  it("moves to Match found when candidates exist", () => {
    assert.equal(stageOf({ report: report("open"), matches: [{ status: "candidate" }] }), 1);
  });
  it("reaches Ownership verified after a passed check", () => {
    assert.equal(stageOf({ report: report("matched"), matches: [{ status: "verified" }] }), 2);
  });
  it("ends at Returned once the handover is confirmed", () => {
    assert.equal(stageOf({ report: report("resolved"), matches: [{ status: "returned" }] }), 3);
  });
  it("has four labelled stages for both report kinds", () => {
    assert.equal(STAGES.lost.length, 4);
    assert.equal(STAGES.found.length, 4);
  });
});
