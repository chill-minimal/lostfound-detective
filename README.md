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
| Tests (64) | [`tests/`](tests) · run `python -m pytest` |
| Web client | [`static/app.js`](static/app.js), WebGL campus source [`frontend/campus3d.js`](frontend/campus3d.js) |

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
- **Google Sign-In (mandatory in production).** ID tokens from Google Identity Services are verified on the server (signature, audience, issuer, expiry, verified email). Reports belong to the signed-in account, which can open and act on them from any device. Other accounts get 403, and names and emails are never shown publicly.
- **Secrets never leave the server.** Finders' hidden details, contact data and token hashes are excluded from every response model (`ReportPublic`). Tests check that they don't leak.
- **Capability tokens.** Tracking codes are 192-bit random values. Only their SHA-256 hash is stored, and comparisons use `hmac.compare_digest`. Codes travel in an `X-Tracking-Code` header, never in URLs.
- **Authorisation on every action.** Only the owner of the lost report can claim. Only the finder can confirm a handover. Wrong pickup codes are rejected.
- **Brute-force protection.** Verification locks after 3 failed attempts, and write endpoints are rate limited per client (HTTP 429).
- **Validated input.** Pydantic limits on every field, a fixed list of campus zones, and a 60-day date window. Uploads are checked by **magic bytes** (JPEG, PNG or WebP only, 5 MB maximum), never by filename.
- **Prompt-injection hygiene.** Claimant text is passed to Gemini as delimited data. Gemini's output is parsed into a strict schema and confidence is clamped to [0, 1].
- **Hardened HTTP.** Strict CSP (no inline scripts or styles), HSTS, `X-Frame-Options: DENY`, `nosniff`, a strict referrer policy, and `Cache-Control: no-store` on the API. The container runs as a non-root user.
- **XSS-safe client.** The frontend builds the DOM through `textContent` only and never uses `innerHTML` with data.

## Accessibility
- Semantic landmarks (`header`, `nav`, `main`, `section`, `footer`), a skip link, and one `h1` with an ordered heading structure.
- Every input has a `<label>`. Required fields and hints are linked with `aria-describedby`, and errors use `aria-invalid` and `role="alert"`.
- The report-type tabs follow the WAI-ARIA tabs pattern, including arrow-key navigation.
- Results, case updates and toasts are announced through `aria-live` regions. The verification step uses a native `<dialog>`, which keeps focus inside it.
- Colour contrast meets WCAG AA, focus rings are visible, the layout is responsive down to 320 px, and `prefers-reduced-motion` is honoured.

## Efficiency
- Matching is deterministic arithmetic plus a cosine similarity over 256-dimension vectors: there is **no model call per pair**. Gemini runs at intake, for at most 3 Detective reviews in parallel, and at verification.
- Early rejection of impossible pairs, a capped candidate pool, and a top-5 limit on candidates.
- Statistics are cached for 15 seconds. Lazy imports keep cold starts and tests fast.
- Plain HTML, CSS and JS with no framework or build step: about 54 KB uncompressed, served gzip-compressed.

---

## Project structure
```
app/
  agents/        intake.py · matcher.py · detective.py · verifier.py · notifier.py · coordinator.py
  services/      llm.py (Gemini) · repository.py (Firestore/memory) · images.py (Cloud Storage/memory)
  main.py        FastAPI app factory, routes, wiring
  security.py    security headers + rate limiter
  schemas.py     API request/response models
  models.py      domain models
  campus.py      campus zones and distances
static/          index.html · styles.css · app.js · campus3d.js (built)
frontend/        campus3d.js source; `npm install && npm run build` bundles it with esbuild
tests/           pytest suite: agents, API workflow, security, uploads
```

## Run locally
```bash
uv venv --python 3.12 .venv && uv pip install --python .venv -r requirements-dev.txt
.venv/bin/uvicorn app.main:app --reload --port 8080      # in-memory store, rule-based agents
.venv/bin/python -m pytest                                # run the test suite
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
