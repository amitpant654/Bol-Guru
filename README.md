# BoloGuru

A voice-first, NCERT-aligned AI tutor for Indian students in Classes 4–10. It covers Maths, English and Science in English and Hindi, including Hinglish. The requirements are in [docs/SPEC.md](docs/SPEC.md).

> **Status: Phase 6 (parent dashboard and voice assistant), keyless exit gate passed locally.**
> - Text-mode lessons, deterministic grading, mastery, revision, doubts, language switching and recovery work without a key (Phases 1–5).
> - Guardians get a progress dashboard built only from saved records, and a voice assistant that can change the schedule only after an explicit confirmation (Phase 6).
> - Everything that needs the provider (voice, rubric grading, embeddings) has been built and tested against fakes, but **not run live yet**: there is no key. Phase status lives in [docs/PHASES.md](docs/PHASES.md).

## Quickstart

```sh
git clone https://github.com/amitpant654/Bol-Guru.git && cd Bol-Guru
docker compose up --build
```

Open http://localhost:3000. You don't need a `.env`, manual migrations or manual seeding. Without `OPENAI_API_KEY`, the page shows **"Voice unavailable: OPENAI_API_KEY is not set on the server"**.

The only requirement is Docker with Compose v2 or later (tested with Docker Compose v5.1.3 and Engine 29.5.2).

## Demo credentials

These are seeded when `SEED_DEMO_DATA=true` (the default). The seed refuses to create them when `APP_ENV=production` (AUTH-07). Every password is `DEMO_PASSWORD`, default **`bologuru-demo`**.

| Role | Email | What you can do |
|---|---|---|
| Guardian | `guardian@demo.bologuru.test` | Manage the two synthetic children (Asha, Class 6; Kabir, Class 4), their schedules, kid mode and deletion |
| Reviewer | `reviewer@demo.bologuru.test` | Review content at `/review` |
| Admin | `admin@demo.bologuru.test` | Read the audit log at `/admin`, and review content |

You can also create your own guardian account at `/signup`. All child profiles must be synthetic (SAFE-01).

**Demo path:**
1. Sign in as the guardian and open *Asha (synthetic)*. Choose *Start session* to enter kid mode.
2. **Text-mode lesson (no key needed, SCN-MATH-01):** choose *Learn: …different denominators* (Asha's language is Hindi; add an `en-IN` child for English) → *Start the lesson* → *Continue*. Answer `two sixths` (the tutor tags the mistake and shows the worked example) → *Continue* → `three fourths` → explain how you got it (stored ungraded without a key) → answer the water-tank problem with `11/12` → summary.
   - Phase 3: after the worked example appears, the **viewer** shows its illustration and steps; *Next step* moves the highlight. After the recheck and the explanation come two new practice items, then the transfer problem. *My progress* shows "Covered 2 of 8 lesson blocks" and "Not mastered yet: … explanation not checked (no grader)" (mastery needs a checked explanation, ADR-0007).
   - **Gap routing:** answer `2/4` to the first question: you are sent to *Equivalent fractions* first, and *Continue where I stopped* brings you back to the same question.
   - **English (SCN-ENG-01):** *Learn: Past-time words with the simple past*: answer "Yesterday I go to school." and you hear "For yesterday, say 'went'. Try again."; "Yesterday I went to school." is accepted.
   - **Science doubts (SCN-SCI-01):** in *Learn: What evaporation is*, type "Why does water evaporate?" in *Ask a question*: the answer comes only from the lesson, then a prediction question (marked "answer checker unavailable" without a key). "Why is the sky blue?" gets "I don't have a reviewed lesson on that yet" and is logged for authors.
   - **Language (SCN-LANG-01/02):** type "Hindi mein samjhao" (or use the *English / हिन्दी* buttons): the same question comes back in Hindi and the lesson continues. "Marathi mein padhao" gets an honest "not yet" and an offer of Hindi or English.
3. **Chapter test (SCN-TEST-01):** back on *My lessons*, choose *Chapter test*. Answer one question at a time; try `nau gyarah` (you are asked to confirm 9/11), type `bas karo` mid-test, reload, and choose *Continue where I stopped*.
4. **Voice:** without a key the lesson page shows "Voice unavailable: OPENAI_API_KEY is not set on the server". With a key in `.env`, choose *Talk instead (voice)* on a secure origin (`http://localhost:3000` counts) and allow the microphone.
5. **Parent dashboard (Phase 6, RPT-01/02):** choose *Return to parent*, sign in as the guardian, and choose *Progress report* next to a child. Pick a subject and a window (*This month*, *Last 30 days* or custom dates). Each figure shows "n of d (p%)" with its window; *Table view with evidence* lists the records behind it. Figures with nothing to divide by say "No data yet". After the lesson in step 2 the scores count the answers that were checked, and *Misconceptions* shows the one `two sixths` was tagged with.
   - **Voice assistant (SCN-PARENT-01/02, needs a key):** *Start voice assistant*, then ask "How did my child's Maths improve this month?" or "Move Wednesday Science to 7 PM". A preview card shows before and after. The schedule changes only when you tap *Confirm change* or say "yes" (15-minute expiry). If the assistant says a number that isn't in the report, the page flags it. Without a key the panel says "Voice unavailable: OPENAI_API_KEY is not set on the server".
6. Sign in as the reviewer. Open an item and compare `en-IN` with `hi-IN`, then approve or reject.

## Architecture

```mermaid
flowchart LR
  B[Browser / PWA] -- "HTTP :3000 (same origin)" --> W[web<br/>Next.js]
  W -- "/api/* rewrite + server fetch" --> A[api<br/>FastAPI]
  A --> DB[(db<br/>Postgres 18 + pgvector)]
  A --> R[(redis)]
  WK[worker<br/>asyncio, api image] -- "heartbeat, attach queue, UI events" --> R
  WK --> DB
  M[migrate<br/>one-shot: alembic + seed] --> DB
  A -- "POST /v1/realtime/calls (SDP relay)" --> OAI[(OpenAI Realtime)]
  B -. "WebRTC audio + oai-events data channel" .-> OAI
  WK -- "sideband WebSocket (tools, transcripts)" --> OAI
  A -- "SSE /api/lessons/{id}/events" --> W
```

Voice flow (VOICE-01..08): the browser sends its SDP offer to `/api/voice/session`; the API relays it with the server key, keeps the `call_id` and queues it; the worker attaches the sideband, runs every tool call through the same engine as text mode, grades the provider's transcript of the child's words, and publishes UI events that reach the browser over SSE.

Services start in this order:
1. `db` and `redis` become healthy.
2. `migrate` runs to completion.
3. `api` and `worker` start and become healthy.
4. `web` starts.

Every long-running service has a healthcheck. The `OPENAI_API_KEY` stays on the server; the browser only ever talks to the web origin.

## Commands

| Command | What it does |
|---|---|
| `docker compose up --build` | Run everything at http://localhost:3000 |
| `make test` | API pytest, which also covers the worker (unit, contract tests against a test-only fake Realtime sideband, integration against real Postgres and Redis), and web Vitest. No key needed. |
| `make test-e2e` | Brings the stack up, then runs Playwright (Chromium, fake media device) against it. `@live` tests are skipped without a key. |
| `make test-live` | Live provider probes (models, rubric grader, transcription H1/H2). They need `OPENAI_API_KEY` and are skipped with a reason without it. |
| `make test-e2e-live` | The `@live` voice tests (SCN-MATH-01, SCN-TEST-01, SCN-ENG-01, SCN-SCI-01, SCN-PARENT-01/02) against the real provider. Needs the key and `make audio-fixtures`. |
| `make audio-mix` | Phase 5 audio suite: the fixtures mixed with noise, echo and background speech at several SNRs (after `audio-fixtures`) |
| `make audio-fixtures` | OBS-04: generates synthetic TTS clips plus a provenance manifest into `tests/e2e/fixtures/audio` (needs the key; writes only `silence.wav` without it) |
| `make check` | Everything: the no-fakes scan, a gitleaks secret scan, `content-check`, ruff and mypy (API, including the worker), ESLint and `tsc --noEmit` (web), and all tests |
| `make content-check` | Content linter: JSON Schema, the prerequisite DAG and CUR-06 completeness for every objective in every supported locale |
| `make down` | Stop everything and delete volumes |

Every `make` target runs its tools inside containers.

## Environment variables

Every variable has a default in `compose.yaml`, so `.env` is optional. [.env.example](.env.example) lists them all. The api, worker and migrate services all receive the same app settings, and each refuses unsafe production values at start (DEP-04, see the notes column). `api/tests/test_env_docs.py` fails if this table, `.env.example`, `compose.yaml` and the code disagree.

| Variable | Service(s) | Required | Default | Purpose |
|---|---|---|---|---|
| `OPENAI_API_KEY` | api, worker | Only for voice, rubric grading and embeddings | *(empty)* | Server-side provider key. Never sent to the browser. Empty = those features are disabled with a stated reason. |
| `OPENAI_BASE_URL` | api, worker | No | `https://api.openai.com/v1` | Provider base URL (the sideband URL is derived from it) |
| `OPENAI_REALTIME_MODEL` | api, worker | No | `gpt-realtime-2.1` | Realtime speech model ([research](docs/research/openai-realtime.md#e-model-ids-and-recommended-defaults)) |
| `OPENAI_REALTIME_VOICE` | api, worker | No | `marin` | Output voice (Hindi quality not yet tested) |
| `OPENAI_TRANSCRIBE_MODEL` | api, worker | No | `gpt-transcribe` | Input transcription used for grading and confirmations (VOICE-08; WebRTC support is research item H1) |
| `OPENAI_GRADER_MODEL` | api, worker | No | `gpt-6-luna` | Rubric grader (structured output) |
| `OPENAI_EMBEDDING_MODEL` | api, worker | No | `text-embedding-3-small` | Embeddings for doubt retrieval (pgvector `vector(1536)`) |
| `APP_ENV` | api, worker, migrate | No | `development` | `production` sets the `Secure` cookie flag, hides `/api/docs`, and refuses the unsafe values marked below |
| `SECRET_KEY` | api, worker, migrate | **Yes in production** | `dev-only-insecure-secret-key-change-me` | JWT and CSRF signing. Production refuses the default or anything under 32 characters. |
| `SESSION_HOURS` | api | No | `12` | Guardian, reviewer and admin session lifetime |
| `STUDENT_SESSION_HOURS` | api | No | `2` | Kid-mode (student) session lifetime |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | db (and the default `DATABASE_URL`) | No | `bologuru` / `bologuru` / `bologuru` | Database credentials |
| `DATABASE_URL` | api, worker, migrate | No | Built from the `POSTGRES_*` values | SQLAlchemy URL (`postgresql+asyncpg://…`) |
| `REDIS_URL` | api, worker | No | `redis://redis:6379/0` | Redis (rate limits, token revocation, voice queue and leases, pub/sub) |
| `APP_TIMEZONE` | api, worker, migrate | No | `Asia/Kolkata` | Default profile timezone for new child profiles |
| `CONTENT_SERVE_MODE` | api, worker, migrate | No | `allow_drafts` | `allow_drafts` serves drafts with a "Draft – not yet teacher-reviewed" badge; `approved_only` serves approved variants only. Production refuses `allow_drafts`. |
| `CONTENT_DIR` | api, migrate | No | `/content` | Where authored content is read from (baked into the image) |
| `SEED_DEMO_DATA` | migrate | No | `true` | Seed the synthetic demo accounts. Production refuses `true`. |
| `DEMO_PASSWORD` | migrate | No | `bologuru-demo` | Password for the seeded demo accounts, set only when an account is first created |
| `STORE_RAW_AUDIO` | api, worker, migrate | No | `false` | Raw audio is never stored; `true` is refused at start in every environment (SAFE-02) |
| `TRANSCRIPT_RETENTION_DAYS` | worker | No | `30` | The worker purges the child's words (answers, grader quotes, unanswered questions) after this many days; verdicts are kept (SAFE-02) |
| `VOICE_MAX_SESSION_MINUTES` | worker | No | `20` | Voice session cap: the worker checkpoints and hangs up (SAFE-04) |
| `VOICE_SILENCE_PROMPT_SECONDS` | worker | No | `15` | REL-03: seconds of silence before one gentle authored prompt |
| `VOICE_SILENCE_PAUSE_SECONDS` | worker | No | `45` | REL-03: seconds of silence before auto-pause with a checkpoint |
| `VOICE_SIDEBAND_RECOVERY_SECONDS` | worker | No | `20` | REL-06: how long to try re-attaching a dropped sideband before ending gracefully |
| `PRICING_FILE` | worker | No | `/config/pricing.yaml` | Price table for per-session cost (OBS-02), baked into the image from `config/` |
| `LOG_LEVEL` | api, worker, migrate | No | `info` | Logging level |
| `WEB_PORT` / `API_PORT` | web / api (host ports) | No | `3000` / `8000` | Host ports. In a real deployment, publish only the web port behind TLS. |
| `API_INTERNAL_URL` | web | No | `http://api:8000` | API address used by the web server. It is also baked into the `/api/*` rewrite **at build time**. |

## Repository layout

| Path | Contents |
|---|---|
| `api/` | FastAPI app (`app/`), Alembic migrations (`migrations/`), pytest suite |
| `api/app/worker.py`, `api/app/voice/` | The worker process (heartbeat, sideband per call) and the Realtime client. The `worker` service runs the api image (ADR-0006). |
| `api/app/tutor/`, `api/app/grading/` | Engine (pure state machine), lesson service, mastery rule, spaced revision, voice tools, number parser and graders |
| `api/app/report.py`, `api/app/schedule.py`, `api/app/parent_tools.py` | Parent reports (one service for dashboard and voice), schedule previews and confirmation, parent voice tools (ADR-0010) |
| `web/` | Next.js App Router (TypeScript strict) with a PWA manifest. The status page is at `/`. |
| `content/` | Authored content (YAML), JSON Schemas, language packs. See [content/README.md](content/README.md). |
| `evals/` | Eval sets: number parser, misconception tagger, English grader and Science retrieval (see `evals/README.md`). |
| `config/pricing.yaml` | Provider prices with source URL and retrieval date (OBS-02) |
| `docs/` | Spec, phase status, research (`research/`), decisions (`decisions/`), metrics (`metrics/`) |
| `tests/e2e/` | Playwright end-to-end tests |

## Known limitations (Phase 6)

- Voice has **not been run live yet** (no key during the build). Research items H1–H4 and H10 are open; see `docs/PHASES.md`.
- Without a key, reasoning answers ("Kaise nikala?") are stored **ungraded**, so no objective can be *mastered* keyless; progress says so plainly (ADR-0007).
- Only o3 has an authored gap mapping (to o1); the 3 illustrations and the mapping are AI drafts awaiting teacher review.
- The parent assistant is tested against the fake sideband only. Confirming by voice relies on input transcription over WebRTC (research H1); the tap on *Confirm change* always works.
- The spoken-figure check flags a wrong number after it was spoken; it doesn't stop the audio. English number words above 99 are read only as digits.
- Consistency counts a slot as attended when any lesson of that subject ran that local day (owner decision). Schedules are versioned from Phase 6 on; earlier edits weren't kept.
- The dashboard lists every evidence record (large JSON for long histories), and there's no "cancel preview" button: previews expire after 15 minutes or are superseded.
- Without a key, open-ended answers (English "tell me what you did yesterday", Science predictions) are saved but **not checked**, and English answers with an unlisted wrong form are asked again.
- Voice recovery (sideband re-attach, provider 429 handling, low-confidence thresholds) is proven against fakes only; re-attach by `call_id` is undocumented by the provider (research H3).
- Doubts are matched by full-text search keyless; Hinglish questions in Latin script are not matched until embeddings exist. Unmatched questions are stored with the child's words (synthetic profiles only; no purge job yet).
- Transcripts in `attempts.answer_text` are not purged yet (SAFE-02 job is later). All data is synthetic.
- All content is an **AI-drafted, unreviewed** set for one chapter (Class 6 *Ganita Prakash* Ch 7, three objectives). The Hindi text needs a native-speaker review.
- The UI is in English. The Hindi UI strings exist in the language pack but aren't wired in yet.
- Logout clears cookies but doesn't revoke a copied token before it expires (ADR-0005).
- The PWA has a manifest and icons but no service worker yet, so there is no offline support.
- Changing `API_INTERNAL_URL` requires rebuilding the web image, because Next.js resolves rewrites at build time.

## Blockers and open questions

See [docs/PHASES.md](docs/PHASES.md#blockers-numbered-whats-needed-and-from-whom).
