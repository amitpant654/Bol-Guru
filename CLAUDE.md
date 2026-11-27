# BoloGuru: Claude Code project rules

BoloGuru is a voice-first, NCERT-aligned AI tutor for Indian students in Classes 4–10 (ages 9–16). It covers Mathematics, English and Science in English and Hindi, including Hinglish. The full requirements are in `docs/SPEC.md` and use stable IDs such as `VOICE-03`. Phase status is in `docs/PHASES.md`. **Read both before doing any work.** If this file, the spec and a prompt disagree, stop and ask.

---

## 1. Phase-gate protocol (always follow)

1. **One phase at a time.** Work only on the phase named in the current prompt. Do not build, stub or scaffold features that belong to a later phase.
2. **Plan first.** Start every phase in plan mode. Restate the scope as a list of spec IDs, list the files you will create or change, and list your unknowns and assumptions. Wait for approval before writing code.
3. **Verify before you build.** Before you use any external fact, check its primary source and record what you found in `docs/research/<topic>.md`, with the URL and the date you accessed it. External facts include API endpoints, event names, model IDs, SDK versions, prices, NCERT book titles, editions and chapter lists. If you cannot verify something, log it as a blocker and ask. **Never guess.**
4. **Ambiguity means asking.** Do not settle an unclear or conflicting requirement silently. Record each decision as an ADR in `docs/decisions/NNNN-<slug>.md`, covering the context, the options, the decision and its consequences.
5. **A phase ends at the exit gate.** Meet the Definition of Done in §5, update `docs/PHASES.md`, write the phase report described in §6, and then **STOP**. Do not start the next phase until I say so.
6. **Report honestly.** Report a partial feature as partial. Report a skipped test as skipped and give the reason. Never say "done" without running the command that proves it.

---

## 2. Non-negotiables

- **No fakes in runtime code.** That rules out mocked providers, canned AI replies, hardcoded scores or progress, simulated speech recognition, and placeholder UI that looks functional. Test doubles live only under `tests/` or `**/tests/**`. When a feature can't run, for example because a key is missing or content is unverified, the UI shows an explicit disabled state that names the reason.
- **No invented facts.** Never invent NCERT titles, editions, chapter numbers or names, ISBNs, URLs, API fields, event names or model IDs. Store an unknown value as `null` with `verification_status: "unverified"`.
- **No NCERT textbook text or images are copied.** Store only verified metadata plus independently authored material, and give every content item `rights` and `provenance` fields.
- **The backend is the only writer of truth.** Only the backend writes grades, attempts, mastery, progress, checkpoints, schedules and reports. The voice model never commits state directly. It calls typed, validated, authorized and idempotent tools.
- **Never run model-generated SQL**, and never build SQL by string concatenation from user or model text. Use SQLAlchemy with bound parameters only.
- **Child data:** use synthetic child profiles and adult testers only. Store no raw audio by default (`STORE_RAW_AUDIO=false`). Real child data stays blocked until a compliance sign-off exists, which is out of scope for this build.
- **Language:** never infer language from accent, and never penalize accent outside pronunciation tasks. The language state changes only on an explicit request or a profile setting.
- **Unsupported languages are declared, not pretended.** Marathi and Spanish exist only as `planned` language packs that have no content.
- **Secrets:** read secrets from environment variables only, and never send `OPENAI_API_KEY` to the browser. Never commit `.env`. Keep `.env.example` complete.

---

## 3. Docker contract (must hold at the end of every phase)

- After `git clone <repo> && cd <repo> && docker compose up --build`, the whole app runs at http://localhost:3000 with **no other steps**: no copying `.env`, no manual migrations and no manual seeding.
- Every variable is passed with a default through `${VAR:-default}` interpolation, so the stack starts even when no `.env` file exists.
- A one-shot `migrate` service runs Alembic migrations and an **idempotent** seed. Other services use `depends_on` with `condition: service_healthy` or `service_completed_successfully`.
- Every long-running service has a `healthcheck`.
- **The app boots without `OPENAI_API_KEY`.** Voice and model-graded features then show "Voice unavailable: OPENAI_API_KEY is not set on the server", while text-mode lessons, deterministic grading and dashboards keep working.
- Every environment variable that any service reads appears in the README table and in `.env.example`, with its purpose, the service that reads it, whether it is required and its default.
- **Template:** this repo was created from a Docker Compose template. Keep the template's compose file name and location, its top-level layout and any required files or sections. If the template conflicts with this file, write an ADR and ask.

---

## 4. Fixed stack (changing it needs an ADR and my approval)

- **Web:** Next.js (App Router) with TypeScript in strict mode, as an installable PWA. The service worker must never cache API responses or child data. The web app proxies `/api/*` to the API service, which keeps it same-origin with httpOnly cookies and no CORS.
- **API:** FastAPI with Pydantic v2, SQLAlchemy 2.x (async) and Alembic.
- **Data:** PostgreSQL with the pgvector extension, plus Redis.
- **Worker:** an async Python worker that owns the realtime sideband connections and runs scheduled jobs (spaced revision, retention, reports). Record the library choice in an ADR.
- **Voice:** the OpenAI Realtime API over WebRTC, through the server-side `POST /v1/realtime/calls` flow plus a sideband WebSocket attached by `call_id`. The model ID comes from the environment, and you must confirm it in `docs/research/openai-realtime.md` before using it.
- **Tests:** pytest and pytest-asyncio for the API, Vitest for the web app, and Playwright (Chromium with a fake media device) for end-to-end tests.
- **Lint and typecheck:** ruff and mypy for the API; ESLint and `tsc --noEmit` for the web app.

---

## 5. Definition of Done (every phase)

- [ ] `docker compose down -v && docker compose up --build` from a clean clone reaches healthy, and the phase's demo path works in a browser.
- [ ] Unit, integration, E2E, audio and fault tests for the phase's scope all pass. Tests that need a live key are marked `@pytest.mark.live` or tagged `@live` in Playwright, and are skipped with an explicit reason when the key is absent. Each skipped live test is listed in the report as **not run**.
- [ ] Lint and typecheck pass for both apps, and `make check` (or the documented equivalent) is green.
- [ ] Runtime code has no `TODO`, `FIXME`, `mock` or `fake` in the phase's scope unless a matching blocker in `docs/PHASES.md` explains it.
- [ ] Quality, latency and cost are measured where feasible and recorded in `docs/metrics/phase-N.md`. Anything that wasn't measured is written as "not measured: <reason>".
- [ ] The README and `.env.example` are updated, and every new environment variable is documented.
- [ ] `docs/PHASES.md` is updated with the status, what works, what doesn't, the blockers and the demo steps.

---

## 6. Phase report format (end every phase with this)

```
## Phase N report
Scope (spec IDs): implemented ✅ / partial ⚠️ / not started ❌, each with file paths + test names as evidence
How to demo: exact steps from a clean clone
Test results: command → pass/fail counts; skipped tests + reason
Metrics: latency / cost / quality numbers, or "not measured: reason"
Verified facts added: docs/research/... (URLs + dates)
Decisions: ADR links
Blockers & open questions: numbered, each with what is needed from me
Known limitations
```

---

## 7. Commands

Filled in during Phase 0 and kept current. Docker is the only host requirement, because every target runs its tools inside containers (the compose `test` profile).

```
docker compose up --build          # run everything at http://localhost:3000
make test                          # api pytest (also covers the worker, ADR-0006; unit + integration vs real db/redis) + web vitest
make test-e2e                      # compose up --wait, then Playwright (Chromium, fake media device) via the `e2e` service
make test-live                     # pytest -m live; skipped with a reason unless OPENAI_API_KEY is set
make test-e2e-live                 # @live Playwright voice tests (needs the key and `make audio-fixtures`)
make audio-fixtures                # OBS-04: synthetic TTS clips + manifest into tests/e2e/fixtures/audio
make check                         # no-fakes scan + gitleaks + content-check + ruff/mypy + eslint/tsc + all tests
make content-check                 # content linter (scripts/content_check.py over content/)
make down                          # stop everything, delete volumes
```

To format Python code: `docker compose --profile test run --rm --build -v ./api:/app api-test ruff format .` The worker code lives in `api/app/` (ADR-0006).

---

## 8. Conventions

- Python code has type hints everywhere and Pydantic models at every boundary, including tool arguments and results.
- Authorization runs in one policy layer that every repository query passes through, scoped by `family_id` and role. Every endpoint has a cross-family denial test.
- All timestamps are stored in UTC. Display and scheduling use the profile timezone, which defaults to `Asia/Kolkata`.
- Logs are structured JSON with a `session_id` and `request_id`. Logs never contain child names, transcripts or secrets.
- Keep diffs small, use conventional commits, and put one logical change in each commit.
