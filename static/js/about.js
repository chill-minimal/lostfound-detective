// How it works: the agents, colleges and test access, privacy.

import { testCodesNote } from "./admin.js?v=20";
import { focusHeading, h, view } from "./core.js?v=20";

export function renderAbout() {
  const agents = [
    [
      "Intake",
      "Reads the photo and description (any language), extracts category, colour, brand and features in English, and builds a semantic fingerprint.",
      "Gemini on Vertex AI, gemini-embedding-001",
    ],
    [
      "Matcher",
      "Scores every open counterpart report on category, attributes, meaning, time and campus distance, and explains each score.",
      "Deterministic scoring",
    ],
    [
      "Detective",
      "Compares the top candidates side by side, photos included, and confirms or rules out look-alikes.",
      "Gemini, multimodal",
    ],
    ["Notifier", "Tells the owner and the finder when something changes.", "Firestore"],
    [
      "Verifier",
      "Asks two questions only the owner can answer, based on the finder's private note, and grades the answers by meaning.",
      "Gemini",
    ],
    ["Coordinator", "Runs the pipeline, issues a one-time pickup code and closes the case on handover.", "Cloud Run"],
  ];
  view.replaceChildren(
    h(
      "div",
      { class: "narrow page" },
      h(
        "div",
        { class: "page-head" },
        h(
          "div",
          {},
          h("h1", { text: "How it works" }),
          h("p", { text: "What happens to a report after you submit it, and who can see what." }),
        ),
      ),
      h(
        "div",
        { class: "prose" },
        h(
          "ol",
          { class: "how" },
          h(
            "li",
            {},
            h(
              "div",
              {},
              h("b", { text: "Report it. " }),
              "Say what it is, where and roughly when. Add a photo if you have one. If you're handing something in, add one detail only the owner would know, like what's on the lock screen.",
            ),
          ),
          h(
            "li",
            {},
            h(
              "div",
              {},
              h("b", { text: "It's checked against everything open. " }),
              "Each report is compared with every open report of the other kind: category, colour, brand, wording, time and how far apart the places are. The closest few are then compared side by side, photos included.",
            ),
          ),
          h(
            "li",
            {},
            h(
              "div",
              {},
              h("b", { text: "Prove it's yours. " }),
              "The person claiming it answers two questions about the finder's private detail. Three wrong attempts lock the claim.",
            ),
          ),
          h(
            "li",
            {},
            h(
              "div",
              {},
              h("b", { text: "Collect it. " }),
              "Once verified, the owner gets a six-character pickup code. The finder types it in when handing the item over, and both reports close.",
            ),
          ),
        ),
        h("h2", { text: "What each step does" }),
        h(
          "table",
          { class: "agents-table" },
          h(
            "thead",
            {},
            h("tr", {}, h("th", { text: "Agent" }), h("th", { text: "What it does" }), h("th", { text: "Built with" })),
          ),
          h(
            "tbody",
            {},
            agents.map(([a, b, c]) =>
              h("tr", {}, h("td", {}, h("b", { text: a })), h("td", { text: b }), h("td", { class: "muted", text: c })),
            ),
          ),
        ),
        h("h2", { text: "Colleges and test access" }),
        h("p", {
          text: "Every report belongs to one college. After signing in with Google you enter your college code; you only see and match items from your own college. College admins see every report from their college on the Admin page, and super admins create colleges.",
        }),
        testCodesNote(),
        h("h2", { text: "Privacy and safety" }),
        h("p", {
          text: "Private details, contact names and tracking codes are never shown publicly. Tracking codes are stored only as hashes. Photos live in a private bucket. Claims are rate limited and lock after three failed attempts. If the AI is unavailable, every step falls back to rule-based logic, so the service keeps working.",
        }),
        h("p", {}, h("a", { class: "btn btn-primary", href: "#/report" }, "Report an item")),
      ),
    ),
  );
  focusHeading();
}
