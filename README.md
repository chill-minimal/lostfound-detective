# Lost & Found Detective

**AI agents that reunite people with their lost belongings on campus.**
Built for PromptWars × NIAT_KKH, Problem Statement 01: *The Lost & Found Detective*.

Students lose ID cards, chargers, wallets and bottles every day, and lost and found reports are kept apart, so items rarely get back to their owners. This app connects lost reports with found items by looking at **photos, descriptions, time and place**. It **checks ownership with questions only the real owner can answer**, notifies both sides, and arranges the handover through a **chain of specialised agents**.

## For evaluators (2-minute tour)

| What | Where |
|---|---|
| Live app | https://lostfound-detective-963137578131.us-central1.run.app (no sign-in needed) |
| API docs (OpenAPI) | `/api/docs` · health `/api/health` · found items `/api/board` |
| Agents | [`app/agents/`](app/agents): `intake.py`, `matcher.py`, `detective.py`, `verifier.py`, `notifier.py`, `coordinator.py` |
| Gemini + embeddings + failover | [`app/services/llm.py`](app/services/llm.py) |
| Security (CSP, rate limit) | [`app/security.py`](app/security.py), Google ID-token checks in [`app/auth.py`](app/auth.py) |
| Colleges and admin roles | [`app/colleges.py`](app/colleges.py) |
| HTTP routers | [`app/api/`](app/api): `public.py`, `reports.py`, `account.py`, `admin.py`, with dependencies in `context.py` |
| Tests (174 Python + 14 JavaScript, 96.45% branch coverage) | [`tests/`](tests) · `python -m pytest` (fails below 95% coverage) · `npm test` |
| Live smoke test | [`scripts/smoke.py`](scripts/smoke.py): `python scripts/smoke.py <url>` (6/6 passing on the live app) |
| Architecture | [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) · contributor rules: [`AGENTS.md`](AGENTS.md) |
| Quality gates | `ruff` (strict rule set incl. bandit, complexity ≤ 10), `mypy --strict`, ESLint, `pip-audit`, all in [CI](.github/workflows/ci.yml) |
| Web client | ES modules in [`static/js/`](static/js) (no framework), WebGL campus source [`frontend/campus3d.js`](frontend/campus3d.js) |

## Problem statement → implementation

| PS 01 requirement | Implementation |
|---|---|
| Match lost and found reports using **images** | Gemini reads the photo at intake (`app/agents/intake.py`); the Detective compares both photos side by side (`app/agents/detective.py`) |
| … using **descriptions** (any language) | Extracted attributes, keyword overlap and 256-d semantic embeddings (`app/agents/matcher.py`, `semantic_score`) |
| … using **timestamps** | Time decay with a clock-slack window; items found before they were lost are rejected (`matcher.py`, `CLOCK_SLACK_HOURS`) |
| … using **locations** | Campus zone map with walking distances (`app/campus.py`, `distance_metres`) |
| **Verify ownership** with questions | Questions from the finder's hidden detail, answers graded by meaning, 3 attempts then lock (`app/agents/verifier.py`, `claims.py`) |
| **Notify** users | Both sides notified on match, verification and handover (`app/agents/notifier.py`) |
| **Agentic workflow** | Coordinator pipeline Intake → Matcher → Detective → Notifier → Verifier → handover, every step traced with timings (`app/agents/coordinator.py`) |
| Safe handover | One-time pickup code checked in constant time (`claims.py`, `confirm_handover`) |

## Criteria → evidence

| Criterion | Evidence |
|---|---|
| **Problem alignment** | Matches lost and found reports by image, description, time and location (`app/agents/intake.py`, `matcher.py`, `detective.py`). Verifies ownership with questions (`verifier.py`), notifies both sides (`notifier.py`), and runs the whole flow as an agent pipeline (`coordinator.py`, `claims.py`). |
| **Code quality** | Every Python module is at most 200 lines and every client module at most 400, enforced by a test (`tests/test_web_client.py`). Docstrings on every public module, class and function (ruff `D`, Google convention); implementations are marked `@override` and type-checked against their protocols. The pipeline is in `app/agents/coordinator.py`, the claim flow in `claims.py`, shared types in `workflow.py`; storage backends in `app/services/memory_store.py` and `firestore_store.py` behind one `Repository` protocol; routers in `app/api/`. Strict ruff (bandit, complexity ≤ 10) and `mypy --strict` for Python; the client is type-checked by TypeScript in `strict` mode through JSDoc (`jsconfig.json`, shared types in `static/js/types.js`), with ESLint and Prettier. All of it runs in CI with 0 errors. |
| **Security** | Cross-site write (CSRF) protection, request IDs and leak-free error responses (`app/guards.py`). Prompt-injection wrapper for all user text sent to Gemini (`untrusted()` in `app/text.py`). Unknown JSON fields are rejected (`extra="forbid"` in `app/schemas.py`). Strict CSP, HSTS preload, a spoof-resistant rate limit, a request size cap (`app/security.py`). Hashed tracking codes, constant-time comparisons, attempt lockout (`app/agents/workflow.py`, `claims.py`). Magic-byte upload checks, `pip-audit` with 0 known vulnerabilities. See [SECURITY.md](SECURITY.md). |
| **Testing** | 174 pytest tests with 96.45% branch coverage (the run fails below 95%), plus 14 `node --test` unit tests for the client helpers (`tests/js/`) and a live smoke test (`scripts/smoke.py`). One repository contract runs against memory and Firestore. Web client tests cover accessibility, WCAG contrast, safe DOM and asset wiring (`tests/`). |
| **Accessibility** | Skip link, uniquely labelled landmarks, labelled fields, `aria-live` status, `role="alert"` errors, native dialogs, visible focus, `prefers-reduced-motion`, AA contrast checked by tests (`tests/test_web_client.py`). |
| **Efficiency** | Deterministic matching with no model call per pair. Gemini runs only at intake, review (top 3, in parallel) and verification, with a fallback model and short deadlines. Cached stats, lazy-loaded 3D, gzip. |
| **Google services** | Gemini and embeddings on Vertex AI, Firestore, Cloud Storage, Cloud Run, Cloud Build, optional Google Sign-In. |

## Measured results

| Check | Result |
|---|---|
| `python -m pytest` | **174 passed**, 96.45% branch coverage (gate: 95%) |
| `npm test` (node --test) | **14 passed** |
| `mypy --strict` | 0 errors |
| `ruff check` / `ruff format --check` | 0 problems |
| `npm run lint` (ESLint) | 0 problems |
| `npm run typecheck` (tsc `strict`, JSDoc) | 0 errors |
| `pip-audit -r requirements.txt` | 0 known vulnerabilities |
| `python scripts/smoke.py <live url>` | 6/6 checks passed |
| Largest module | Python ≤ 200 lines, client ≤ 400 lines (enforced by a test) |
| `npm run format:check` (Prettier) | All files formatted |
| Public API docstrings (ruff `D`) | 0 missing |

**Try the main flow:** Report an item → *I lost something* → "black HP laptop charger with a braided cable" at *Library* → submit → open the match → *This is mine* → answer "yellow smiley sticker" and "red velcro tie" → you get a pickup code.

**Optional features, switched off for judging:** Google Sign-In (`GOOGLE_CLIENT_ID`, `REQUIRE_SIGN_IN`) and per-college access (test college student code `DEMO2026`, admin code `DEMOADMIN`). With sign-in off, everyone uses the demo campus and tracking codes.

---

## How it works

```mermaid
flowchart LR
    U[Student reports<br/>lost / found item] --> C{{Coordinator agent}}
    C --> I[Intake agent<br/>Gemini reads photo + text]
    I --> M[Matcher agent<br/>category, attributes, keywords,<br/>semantic embeddings, time, distance]
    M --> X[Detective agent<br/>Gemini compares both reports<br/>and both photos side by side]
    X --> N[Notifier agent<br/>alerts owner and finder]
    N --> V[Verifier agent<br/>Gemini asks and grades<br/>ownership questions]
    V --> H[Coordinator issues<br/>one-time pickup code]
    H --> D[Finder confirms handover<br/>case closed]
```

| Agent | Responsibility | How |
|---|---|---|
| **Intake** | Turns a photo and free text **in any language** (English, Telugu, Hindi, Tamil…) into English attributes (category, colour, brand, features, keywords), plus a **semantic embedding** | Gemini on Vertex AI with a typed JSON response schema, and `gemini-embedding-001` (256 dimensions). Falls back to rules if the model is unavailable |
| **Matcher** | Finds and ranks counterpart reports, and explains *why* they match with a per-signal breakdown | Weighted, deterministic score: category 30%, colour & brand 20%, description 25% (40% keyword overlap + 60% embedding similarity, so "నల్ల HP ఛార్జర్" matches "black HP charger"), time 15%, campus distance 10%. Impossible pairs are rejected early |
| **Detective** | A second opinion on the top 3 candidates: is this the **same physical item**? | Gemini receives both public reports **and both photos**, and returns a verdict (same / possibly / different), a confidence and a two-sentence rationale. Reviews run in parallel. The verdict re-ranks candidates (65% matcher, 35% detective), and confident "different" verdicts are vetoed. Hidden details are never shared with it |
| **Notifier** | Notifies the owner and the finder of a candidate match, a verification or a handover | In-app inbox per report, stored in Firestore |
| **Verifier** | Proves ownership before anything is handed over | The finder records a **hidden detail** that is never shown publicly. Gemini writes questions about it without giving the answer away, then grades the claimant's answers by meaning rather than exact wording. 3 attempts, then the claim locks |
| **Coordinator** | Runs the workflow, issues a 6-character pickup code, closes the case after handover, and records every step in a visible **agent timeline** | Orchestration layer that wires the other agents together |

### User journey
1. **Report**: "I lost something" or "I found something", with an optional photo, a description, the campus location and the time. Finders also add a hidden detail.
2. **Instant matching**: the agent timeline shows what each agent did, and match cards show a confidence ring with the reasons for the match.
3. **Claim**: the owner taps *This is mine* and answers the Verifier's questions.
4. **Pickup**: once verified, the owner gets a pickup code and the handover location.
5. **Handover**: the finder enters the owner's code and both cases close.

A private **tracking code** (`report_id.secret`) lets either person reopen their case from any device. No account is needed. Open cases **refresh themselves** every 15 seconds, and a toast announces any update.

### The app
- **Explore (home):** a full-screen **WebGL campus** (three.js) you can turn, zoom and tap, like a maps app. Block height = items handed in, coral pins = lost reports. The found items list sits in a side panel on desktop and a bottom sheet on phones, and tapping a block filters it. The scene renders only while visible and respects reduced motion.
- **App shell:** a side rail on desktop, a bottom tab bar with a raised report button on phones, and item details and verification as bottom sheets.
- **Report:** a focused 3-step flow (item → where & when → your details) with a review step. Photos are resized in the browser before upload.
- **Case:** a status tracker (Reported → Match found → Verified → Returned), match cards with reasons, the Detective's note and a score breakdown, the claim and handover actions, a persistent pickup code for the verified owner, updates and the agent activity log. It refreshes itself every 15 seconds.
- **My reports:** every case filed from this device, with live status. Any case can also be opened with its tracking code.

### Colleges and admins
- **Every report belongs to a college.** After signing in with Google, a user enters their college's code. Matching, the map, the item list and stats only ever include their own college.
- **College admins** join with their college's admin code and get an **Admin page** listing every report from their college, with filters for type, status and search.
- **Super admins** (`ADMIN_EMAILS`) create colleges (each gets a student code and a one-time admin code) and can filter across all colleges.
- **Test college for judges:** student code `DEMO2026`, college admin code `DEMOADMIN`. Both are shown on the sign-in, join and How it works screens.

### What makes it more than a form
- **Explainable AI:** every match shows the reasons, a *Why this score?* bar chart for each signal, and the Detective's note in plain words.
- **Observable agents:** the case timeline records each agent's step with its **latency** (e.g. Intake 5.7 s, Matcher 3 ms, Detective 3.7 s).
- **Campus activity map:** a live SVG heatmap (`/api/insights`) of open lost and found reports per location, with the current hotspot. Selecting a place filters the board.
- **Multilingual by design:** reports and ownership answers can be written in Indian languages, and matching works across languages.

---

## Google services used

| Service | Use |
|---|---|
| **Gemini on Vertex AI** (`gemini-3.5-flash`, `google-genai` SDK) | Reads photos in multimodal mode, extracts and translates attributes, compares candidate pairs side by side (Detective), generates ownership questions and grades answers |
| **Vertex AI Embeddings** (`gemini-embedding-001`) | Multilingual semantic fingerprints for meaning-based matching; older reports are backfilled at start-up |
| **Cloud Run** | Serverless hosting for the container (scales to zero, max 3 instances) |
| **Firestore** (Native mode) | Reports, matches and notifications |
| **Cloud Storage** | Item photos in a **private** bucket (public access prevention on), streamed through the API |
| **Cloud Build / Artifact Registry** | Builds the container image from source |
| **IAM** | A dedicated service account with only the roles it needs: `datastore.user`, `aiplatform.user`, and object admin on one bucket |

No API keys exist anywhere: every Google call authenticates with the Cloud Run service account through Application Default Credentials.

**Resilience:** each Gemini call has a tight deadline (9 s for extraction, 14 s for judgement) and fails over automatically from `gemini-3.5-flash` to `gemini-3.1-flash-lite`. If both are unavailable, every agent falls back to deterministic rules, so the app keeps working.

---

## Security
- **Google Sign-In (optional, off for judging).** When `GOOGLE_CLIENT_ID` is set, ID tokens from Google Identity Services are verified on the server (signature, audience, issuer, expiry, verified email). Reports belong to the signed-in account, which can open and act on them from any device. Other accounts get 403, and names and emails are never shown publicly.
- **Secrets never leave the server.** Finders' hidden details, contact data and token hashes are excluded from every response model (`ReportPublic`). Tests check that they don't leak.
- **Capability tokens.** Tracking codes are 192-bit random values. Only their SHA-256 hash is stored, and comparisons use `hmac.compare_digest`. Codes travel in an `X-Tracking-Code` header, never in URLs.
- **Authorisation on every action.** Only the owner of the lost report can claim. Only the finder can confirm a handover. Wrong pickup codes are rejected.
- **Brute-force protection.** Verification locks after 3 failed attempts, and write endpoints are rate limited per client (HTTP 429).
- **Validated input.** Pydantic limits on every field, a fixed list of campus zones, and a 60-day date window. Uploads are checked by **magic bytes** (JPEG, PNG or WebP only, 5 MB maximum), never by filename.
- **Prompt-injection hygiene.** Claimant text is passed to Gemini as delimited data. Gemini's output is parsed into a strict schema and confidence is clamped to [0, 1].
- **Hardened HTTP.** Strict CSP: `'self'` only, no inline scripts, and no inline styles unless Google Sign-In is switched on (its button needs them). Also HSTS, `Cross-Origin-Opener-Policy`, `Cross-Origin-Resource-Policy`, `X-Frame-Options: DENY`, `nosniff`, a strict referrer policy, and `Cache-Control: no-store` on the API. The container runs as a non-root user.
- **XSS-safe client.** The frontend builds the DOM through `textContent` only. ESLint forbids `innerHTML` and `outerHTML`.
- **Spoof-resistant rate limiting.** The limiter keys on the address Cloud Run's front end appends to `X-Forwarded-For`, so forged leading entries can't dodge it (tested).
- **Patched dependencies.** Every dependency is pinned, `pip-audit` runs in CI (0 known vulnerabilities), and Dependabot proposes updates weekly. See [SECURITY.md](SECURITY.md).

## Accessibility
- Semantic landmarks (`aside`, uniquely labelled `nav`s, `main`), a skip link, and one `h1` per screen. Focus moves to it on every route change, and the page title follows.
- Every input has a `<label>`. Required fields and hints are linked with `aria-describedby`, and errors use `aria-invalid` and `role="alert"`.
- The lost/found switch is a native radio group (arrow keys work), and the three report steps are an ordered list with `aria-current="step"`.
- Results, case updates and toasts are announced through `aria-live` regions. The verification step uses a native `<dialog>`, which keeps focus inside it.
- Text contrast meets WCAG AA (secondary text is at least 4.9:1), focus rings are visible, the layout is responsive down to 320 px, and `prefers-reduced-motion` is honoured.

## Efficiency
- Matching is deterministic arithmetic plus a cosine similarity over 256-dimension vectors: there is **no model call per pair**. Gemini runs at intake, for at most 3 Detective reviews in parallel, and at verification.
- Early rejection of impossible pairs, a capped candidate pool, and a top-5 limit on candidates.
- Statistics and insights are cached per college for 15 seconds (a thread-safe TTL cache) and cleared on every write. Lazy imports keep cold starts and tests fast.
- Plain HTML, CSS and native ES modules with no framework: the app logic is served as-is, gzip-compressed. The 3D campus (three.js) is bundled separately and lazy-loaded only on Explore.

---

## Project structure
```
app/
  agents/        intake · matcher · detective · verifier · notifier · coordinator (pipeline)
                 claims (claim, verify, handover) · workflow (shared types, ownership checks)
  services/      llm (Gemini + failover) · images (Cloud Storage/memory) · queries (read side)
                 repository (protocol) · memory_store · firestore_store · store_common
  api/           routers: public, reports, account, admin, web · context.py: injected dependencies
  main.py        app factory: wires agents, storage, middleware and routers
  security.py    CSP + security headers, rate limiter, request size cap
  guards.py      cross-site write protection, request IDs, leak-free errors
  schemas/       request and response shapes: reports, campus, accounts
  models.py · campus.py · colleges.py · auth.py · text.py
static/          index.html · styles.css · campus3d.js (built from frontend/)
static/js/       ES modules: core, format, router, explore, report, report-fields, case, case-match,
                 my-cases, cases-store, admin, auth, about, main
frontend/        campus3d.js source (`npm run build` bundles it with esbuild)
tests/           pytest suites; tests/js: node --test unit tests for the client helpers
scripts/         smoke.py: checks a live deployment
docs/            ARCHITECTURE.md
```

## Run locally
```bash
uv venv --python 3.12 .venv && uv pip install --python .venv -r requirements-dev.txt
.venv/bin/uvicorn app.main:app --reload --port 8080      # in-memory store, rule-based agents
.venv/bin/python -m pytest                                # tests + coverage gate (95%)
.venv/bin/ruff check app tests && .venv/bin/mypy           # lint + strict type check
npm ci && npm run check                                   # ESLint + client unit tests
python scripts/smoke.py http://127.0.0.1:8080            # smoke-test a running server
```
To use Gemini locally: `gcloud auth application-default login`, then set `USE_GEMINI=true GOOGLE_CLOUD_PROJECT=<project>`.

## Deploy to Cloud Run
```bash
gcloud run deploy lostfound-detective --source . --region us-central1 \
  --service-account lostfound-run@<project>.iam.gserviceaccount.com --allow-unauthenticated \
  --set-env-vars GOOGLE_CLOUD_PROJECT=<project>,USE_GEMINI=true,STORAGE_BACKEND=firestore,IMAGE_BUCKET=<bucket>
```

| Variable | Default | Meaning |
|---|---|---|
| `USE_GEMINI` | `false` | Enable the Gemini-powered agents |
| `GEMINI_MODEL` / `GEMINI_LOCATION` | `gemini-3.5-flash` / `global` | Vertex AI model and endpoint |
| `GEMINI_FALLBACK_MODEL` | `gemini-3.1-flash-lite` | Model used when the primary one times out or errors |
| `EMBEDDING_MODEL` | `gemini-embedding-001` | Vertex AI embedding model |
| `STORAGE_BACKEND` | `memory` | `firestore` in production |
| `IMAGE_BUCKET` | – | Private Cloud Storage bucket for photos |
| `MATCH_THRESHOLD` | `0.55` | Minimum match score to propose a match |
| `RATE_LIMIT_PER_MINUTE` | `30` | Write requests per client per minute |
| `SEED_DEMO` | `true` | Seed demo found items when the store is empty |
| `GOOGLE_CLIENT_ID` | – | OAuth web client ID; turns on Google Sign-In |
| `REQUIRE_SIGN_IN` | `false` | `true` makes signing in with Google mandatory to file reports (on in production) |
| `ADMIN_EMAILS` | – | Comma-separated super-admin emails (create colleges, see every college) |

The interactive API docs are served at `/api/docs`.
