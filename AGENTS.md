# Contributor guide (people and coding agents)

## Layout
- `app/agents/`: the agents. `coordinator.py` runs the pipeline, `claims.py` the claim flow, `workflow.py` holds shared types.
- `app/api/`: thin FastAPI routers. Dependencies (context, user, admin scope) live in `context.py`.
- `app/services/`: Gemini (`llm.py`), storage behind the `Repository` protocol, images, read-side `queries.py`.
- `static/js/`: framework-free ES modules. Pure helpers go in `format.js` so Node can unit-test them.

## Rules
- **Types:** `mypy --strict` passes. Implementations of a protocol subclass it and mark methods `@override`.
  The client is checked by `tsc` in strict mode through JSDoc; shared shapes live in `static/js/types.js`.
- **Docs:** every public module, class and function has a docstring (ruff `D`, Google style).
- **Size:** Python modules stay under 200 lines, client modules under 400 (a test enforces this).
- **Security:**
  - User text reaches Gemini only through `untrusted()` (`app/text.py`).
  - Responses use the public models (`ReportPublic`, `MatchView`), so private details never leak.
  - JSON bodies forbid unknown fields.
  - The DOM is built with `h()` and `textContent`; ESLint forbids `innerHTML`.
- **Tests:** every behaviour change ships with a test. Gemini and Google Cloud are faked, so the suite runs offline.

## Before you push
```bash
.venv/bin/ruff check app tests scripts && .venv/bin/ruff format --check app tests scripts
.venv/bin/mypy
.venv/bin/python -m pytest          # coverage gate: 95%
npm run check                       # ESLint, tsc (strict), Prettier, node --test
python scripts/smoke.py <url>       # after deploying
```
Commit messages describe the change itself, in the imperative ("Split the storage backends").
