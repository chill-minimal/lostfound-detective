# Architecture

```
Browser (static/js ES modules)          Cloud Run: FastAPI (app/)
  router.js -> explore / report / case     app/api/*        HTTP routers, input validation
  core.js   -> api() with tracking code    app/api/context  injected AppContext, auth, admin scope
                    |  HTTPS + strict CSP   app/agents/*     the six agents (below)
                    v                       app/services/*   Gemini, Firestore, Cloud Storage, queries
```

## Request flow: filing a report
1. `POST /api/reports` (`app/api/reports.py`) validates the `ReportForm`: zone, 60-day window, hidden detail, photo magic bytes, size cap.
2. `Coordinator.submit_report` runs the pipeline and records every step in the report's trace:
   **Intake** (Gemini: attributes + embedding) → **Matcher** (deterministic, explainable score) →
   **Detective** (Gemini compares the top 3 side by side, in parallel) → **Notifier**.
3. The response carries a one-time tracking code; only its SHA-256 hash is stored.

## Claim flow
`claim` → **Verifier** writes questions from the finder's hidden detail → `verify` grades answers by meaning
(3 attempts, then the claim locks) → a pickup code → `handover` closes both reports.

## Design decisions
| Decision | Why |
|---|---|
| Deterministic matcher, Gemini only at intake, review and verification | No model call per pair: cheap, fast, testable, explainable |
| Primary model with a lighter fallback, short per-call deadlines | A latency spike never blocks a student |
| Repository and image-store protocols | Firestore/Cloud Storage in production, in-memory in tests; one contract test runs on both |
| Read-side queries in `app/services/queries.py` | Routers stay thin; queries are unit-tested directly |
| No frontend framework, DOM built with `textContent` | Small payload, XSS-safe by construction, enforced by ESLint and tests |
| 3D campus lazy-loaded | Only Explore pays for three.js |

## Quality gates (CI)
ruff (strict, incl. bandit and complexity ≤ 10) · ruff format · mypy --strict · pytest with a 95% branch-coverage gate ·
pip-audit · ESLint · esbuild bundle.
