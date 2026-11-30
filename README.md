# BoloGuru

[![ci](https://github.com/amitpant654/Bol-Guru/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/amitpant654/Bol-Guru/actions/workflows/ci.yml)

A Class 6 learning pilot for NCERT-aligned Maths, English and Science in English and Hindi, including Hinglish. The current curriculum covers fractions, simple past tense and evaporation. The requirements are in [docs/SPEC.md](docs/SPEC.md).

Hosted deployment runs without Docker Desktop: see [the Docker-free hosting setup](docs/deploy-without-local-docker.md). Vercel builds, Supabase migrations and API/database/Redis connectivity pass; the current live voice status is recorded below.

Live update, 30 November 2026: [BoloGuru](https://bologuru-beta.vercel.app) is publicly accessible, the owner has approved the current 262 lesson variants, and production voice is enabled. A real WebRTC audio smoke test passed. Voice has a three-session weekly allowance per parent/family account and a 20-minute cap per call. The hosted worker remains manually operated for testing windows; see [activation evidence and worker controls](docs/metrics/voice-activation.md). Earlier phase reports below retain their original test scope and dates.

> **Status: Phase 7 (hardening and release readiness), keyless exit gate passed locally.**
> - Text-mode lessons, deterministic grading, mastery, revision, doubts, language switching and recovery work without a key (Phases 1–5).
> - Guardians get a progress dashboard built only from saved records, and a voice assistant that can change the schedule only after an explicit confirmation (Phase 6).
> - Production hardening, a threat model, a DPDP compliance checklist, supply-chain scans and a load test are in place (Phase 7).
> - Everything that needs the provider (voice, rubric grading, embeddings) has been built and tested against fakes, but **not run live yet**: there is no key.
> - **Synthetic data only:** no real child data until a compliance sign-off ([docs/compliance.md](docs/compliance.md)).
> - Phase status: [docs/PHASES.md](docs/PHASES.md). Spec coverage: [docs/spec-coverage.md](docs/spec-coverage.md).

## Class 6 pilot journey

Students start at Today, where saved checkpoints, due revision, follow-up practice and curriculum prerequisites determine the next activity. Subjects shows the complete skill journey, and My progress distinguishes explored activities, pending checks and demonstrated mastery. Explicit language changes persist to the learner profile.

Guardian setup follows Account → Consent → Learner → Ready. New profiles use Class 6 in the interface. Existing profiles retain access to their saved data. An optional subject priority influences curriculum recommendations. The parent dashboard summarizes the last seven local days from the report service. Reviewers can inspect readiness and preview all content for an objective.

Migration 0009 adds an optional learning priority. The normal Compose migration service applies it. Follow-up practice is derived from a completed, unmastered lesson checkpoint and becomes due the next day. Human content review and live-provider validation remain pending. Current verification and limitations are recorded in [the pilot report](docs/metrics/class-6-pilot.md).

## Quickstart

```sh
git clone https://github.com/amitpant654/Bol-Guru.git && cd Bol-Guru
docker compose up --build
```

For tools that require the filename `docker-compose.yml`, use:

```sh
docker compose -f docker-compose.yml up --build
```

`docker-compose.yml` links to the existing `compose.yaml`, so both commands use the same
configuration, including the default `3000:3000` web port mapping.

Open http://localhost:3000. You don't need a `.env`, manual migrations or manual seeding. Without `OPENAI_API_KEY`, the page shows **"Voice unavailable: OPENAI_API_KEY is not set on the server"**.

The only requirement is Docker with Compose v2 or later (tested with Docker Compose v5.1.3 and Engine 29.5.2).

## Demo credentials

These are seeded when `SEED_DEMO_DATA=true` (the local default). Production requires explicit `PUBLIC_DEMO_ACCESS=true` as well (ADR-0013). The sign-in page offers the credentials on hosted/public sites when enabled. Every password is `DEMO_PASSWORD`, default **`bologuru-demo`**. Public demo staff accounts are read-only, the demo admin sees only demo activity, and the original demo child sign-ins stay fixed. Private accounts retain their usual permissions.

| Role | Email | What you can do |
|---|---|---|
| Guardian | `guardian@demo.bologuru.test` | Manage the two synthetic Class 6 children (Asha and Kabir), their schedules and progress |
| Child | `asha-demo` or `kabir-demo` (both Class 6), on the *Child* tab | Learn: lessons, tests, revision and own progress (ADR-0012) |
| Reviewer | `reviewer@demo.bologuru.test` | Review content at `/review` |
| Admin | `admin@demo.bologuru.test` | Read the audit log at `/admin`, and review content |

In development the sign-in page (`/login`) lists these accounts with a one-click *Use* button. It never shows them in production, and it never shows a password you overrode with `DEMO_PASSWORD`. You can also create your own guardian account at `/signup`. All child profiles must be synthetic (SAFE-01).

**New parent signup:** Homepage **Sign up** opens seven steps: parent credentials and consent, child name, class, subjects (with optional goals and starting subject), primary language, schedule confirmation, then child credentials. Classes 4–10 are listed; Class 6 is available and the others are marked Coming soon. The suggested schedule is Monday, Wednesday, and Friday at 17:00 in the profile timezone, 20 minutes per session, and can be customized.

**Teaching material:** Each available course exposes illustrated notes for every lesson at `/student/material/{objectiveId}`. New learning opens the notes before practice; **Teaching material** in the tutor returns to them at any time. Notes include approved explanations, illustrations with captions, worked examples, English/Hindi selection and links between lessons. Reading alone does not award mastery or test scores. The current Class 6 pilot has nine illustrated lessons across Maths, English and Science; profiles see their selected subjects.

**Student progress and rewards:** **My progress** shows a seven-day question graph, subject mastery bars, daily figures and a lesson-by-lesson learning table. Points, levels, badges, streaks and a three-day weekly practice goal come from saved learning evidence: 10 XP per different practice question tried, another 10 XP for its first correct solution and 100 XP per verified mastered skill. Repeats and idle time earn no extra points; points do not certify mastery. Test attempts are excluded from live reward totals. Dates follow the student profile's timezone. The Study page links to these milestones.

The flow saves non-password choices to the parent account and resumes after refresh or sign-in. Final submission creates the child and schedule together. The ready screen offers Parent dashboard and Child sign-in. Existing API clients retain their signup behavior; the homepage opts into the saved journey with `onboarding: true`.

**Demo path:**
1. On the sign-in page choose the *Child* tab and sign in as `asha-demo` (or use the demo box). Each child has their own username and password, set by the guardian on the child's page (ADR-0012).
2. **Text-mode lesson (no key needed, SCN-MATH-01):** choose *Learn: …different denominators* (Asha's language is Hindi; add an `en-IN` child for English) → *Start the lesson* → *Continue*. Answer `two sixths` (the tutor tags the mistake and shows the worked example) → *Continue* → `three fourths` → explain how you got it (stored ungraded without a key) → answer the water-tank problem with `11/12` → summary.
   - Phase 3: after the worked example appears, the **viewer** shows its illustration and steps; *Next step* moves the highlight. After the recheck and the explanation come two new practice items, then the transfer problem. *My progress* shows "Covered 2 of 8 lesson blocks" and "Not mastered yet: … explanation not checked (no grader)" (mastery needs a checked explanation, ADR-0007).
   - **Gap routing:** answer `2/4` to the first question: you are sent to *Equivalent fractions* first, and *Continue where I stopped* brings you back to the same question.
   - **English (SCN-ENG-01):** *Learn: Past-time words with the simple past*: answer "Yesterday I go to school." and you hear "For yesterday, say 'went'. Try again."; "Yesterday I went to school." is accepted.
   - **Science doubts (SCN-SCI-01):** in *Learn: What evaporation is*, type "Why does water evaporate?" in *Ask a question*: the answer comes only from the lesson, then a prediction question (marked "answer checker unavailable" without a key). "Why is the sky blue?" gets "I don't have a reviewed lesson on that yet" and is logged for authors.
   - **Language (SCN-LANG-01/02):** type "Hindi mein samjhao" (or use the *English / हिन्दी* buttons): the same question comes back in Hindi and the lesson continues. "Marathi mein padhao" gets an honest "not yet" and an offer of Hindi or English.
3. **Chapter test (SCN-TEST-01):** back on *My lessons*, choose *Chapter test*. Answer one question at a time; try `nau gyarah` (you are asked to confirm 9/11), type `bas karo` mid-test, reload, and choose *Continue where I stopped*.
4. **Voice:** without a key the lesson page shows "Voice unavailable: OPENAI_API_KEY is not set on the server". With a key in `.env`, choose *Talk instead (voice)* on a secure origin (`http://localhost:3000` counts) and allow the microphone.
5. **Parent dashboard (Phase 6, RPT-01/02):** choose *Sign out*, sign in as the guardian, and choose *Progress report* next to a child. Pick a subject and a window (*This month*, *Last 30 days* or custom dates). Each figure shows "n of d (p%)" with its window; *Table view with evidence* lists the records behind it. Figures with nothing to divide by say "No data yet". After the lesson in step 2 the scores count the answers that were checked, and *Misconceptions* shows the one `two sixths` was tagged with.
   - **Voice assistant (SCN-PARENT-01/02, needs a key):** *Start voice assistant*, then ask "How did my child's Maths improve this month?" or "Move Wednesday Science to 7 PM". A preview card shows before and after. The schedule changes only when you tap *Confirm change* or say "yes" (15-minute expiry). If the assistant says a number that isn't in the report, the page flags it. Without a key the panel says "Voice unavailable: OPENAI_API_KEY is not set on the server".
6. Sign in as the reviewer. Open an item and compare `en-IN` with `hi-IN`, then approve or reject.

## Architecture

```mermaid
flowchart LR
  B[Browser / PWA] -- "HTTP :3000 (same origin, nonce CSP)" --> W[web<br/>Next.js + proxy.ts headers]
  W -- "/api/* rewrite + server fetch" --> A[api<br/>FastAPI]
  A --> DB[(db<br/>Postgres 18 + pgvector<br/>db/Dockerfile)]
  A --> R[(redis)]
  WK[worker<br/>asyncio, api image<br/>sideband, revision, retention] -- "heartbeat, attach queue, UI events" --> R
  WK --> DB
  M[migrate<br/>one-shot: alembic + seed] --> DB
  A -- "POST /v1/realtime/calls (SDP relay)" --> OAI[(OpenAI Realtime)]
  B -. "WebRTC audio + oai-events data channel" .-> OAI
  WK -- "sideband WebSocket (tools, transcripts)" --> OAI
  A -- "SSE lesson and parent events" --> W
```

Voice flow (VOICE-01..08), for a lesson (`student_lesson`) or the parent assistant (`parent_assistant`, parent tools only):
1. The browser sends its SDP offer to `/api/voice/session`.
2. The API relays it with the server key, keeps the `call_id` and queues it.
3. The worker attaches the sideband and runs every tool call through the same backend services as text mode and the dashboard.
4. It grades, or confirms with, the provider's transcript of the speaker's own words.
5. It publishes UI events that reach the browser over SSE.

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
| `make check` | Everything: the no-fakes scan, a gitleaks secret scan, `content-check`, ruff and mypy (API, including the worker), ESLint and `tsc --noEmit` (web), and all tests (unit, integration, eval, fault, keyless audio) |
| `make audit` | Supply chain: pip-audit (from `uv.lock`), npm audit (web and e2e), Trivy over every deployed image (fails on fixable HIGH/CRITICAL), and gitleaks over the full git history. CI runs it on every push. |
| `make load-test` | A small load test through the web proxy (50 synthetic families, 50 concurrent users, 60 s) with per-endpoint RPS and p50/p95/p99 |
| `make content-check` | Content linter: JSON Schema, the prerequisite DAG and CUR-06 completeness for every objective in every supported locale |
| `make down` | Stop everything and delete volumes |

Every `make` target runs its tools inside containers.

## Metrics summary

Full numbers, with how they were measured: [docs/metrics/](docs/metrics/) (phase-7.md has the final run).

| What | Result |
|---|---|
| Tests (keyless) | 573 API, 25 web, 25 E2E pass. 12 live API and 7 live E2E tests are **not run** (no key) |
| Evals | parser 91/91; misconception tagger 78/78; Hinglish code-switch 47/48; English grader (deterministic tier) correct P/R 1.00/1.00, incorrect recall 0.68; Science retrieval hit 81%, false match 0% |
| Load (50 concurrent users, through the proxy) | 258 req/s, 0 errors. Report p50 69 ms, p95 207 ms. Lesson turn p50 50 ms, p95 188 ms |
| Clean clone → healthy | Build 34 s (`--no-cache`) plus start 20 s, no `.env` |
| Supply chain | No known vulnerable Python or npm dependencies; no fixable HIGH/CRITICAL in any deployed image; no secrets in 69 commits |
| Voice latency and cost | **Not measured: no key** |

## Security and compliance

- Threat model: [docs/security/threat-model.md](docs/security/threat-model.md)
- Hardening decisions: [ADR-0011](docs/decisions/0011-production-hardening.md)
- How to report an issue: [SECURITY.md](SECURITY.md)
- DPDP checklist, with what is required before real child data: [docs/compliance.md](docs/compliance.md). It is not a legal claim.

## Licence

- **Code:** [MIT](LICENSE).
- **Authored learning material in `content/`:** [CC BY 4.0](content/LICENSE).
- No NCERT textbook text or images are included; NCERT titles and chapter metadata are factual references only.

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
| `STUDENT_SESSION_HOURS` | api | No | `2` | Child (student) session lifetime |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | db (and the default `DATABASE_URL`) | No | `bologuru` / `bologuru` / `bologuru` | Database credentials |
| `DATABASE_URL` | api, worker, migrate | No | Built from the `POSTGRES_*` values | SQLAlchemy URL (`postgresql+asyncpg://…`) |
| `PGSSLROOTCERT` | hosted api, worker, migration client | For hosted Supabase certificate verification | `/config/supabase-ca.crt` in `Dockerfile.vercel`; unset in Compose | Public Supabase CA used by asyncpg with `ssl=verify-full`; local Compose connections retain their existing defaults. |
| `REDIS_URL` | api, worker | No | `redis://redis:6379/0` | Redis (rate limits, token revocation, voice queue and leases, pub/sub) |
| `APP_TIMEZONE` | api, worker, migrate | No | `Asia/Kolkata` | Default profile timezone for new child profiles |
| `CONTENT_SERVE_MODE` | api, worker, migrate | No | `allow_drafts` | `allow_drafts` serves drafts with a "Draft – not yet teacher-reviewed" badge; `approved_only` serves approved variants only. Production refuses `allow_drafts`. |
| `CONTENT_DIR` | api, migrate | No | `/content` | Where authored content is read from (baked into the image) |
| `SEED_DEMO_DATA` | api, worker, migrate | No | `true` | Seed and advertise synthetic demo accounts. Production requires `PUBLIC_DEMO_ACCESS=true`. |
| `PUBLIC_DEMO_ACCESS` | api, worker, migrate | No | `false` | Explicitly allow production/public demo credentials; shared staff are read-only and original demo child credentials are fixed. |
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
| `api/app/ratelimit.py`, `api/app/retention.py`, `api/app/config.py` | Per-account rate limits, the SAFE-02 retention purge, DEP-04 production refusals (ADR-0011) |
| `db/` | Postgres image: the pinned pgvector build plus security updates, runs as `postgres` |
| `web/` | Next.js App Router (TypeScript strict), installable PWA (manifest plus a static-only service worker), `proxy.ts` security headers. The status page is at `/`. |
| `content/` | Authored content (YAML), JSON Schemas, language packs. See [content/README.md](content/README.md). |
| `evals/` | Eval sets: number parser, misconception tagger, English grader, Science retrieval and Hinglish code-switch (see `evals/README.md`). |
| `config/pricing.yaml` | Provider prices with source URL and retrieval date (OBS-02) |
| `docs/` | Spec, phase status, spec coverage, compliance checklist, threat model (`security/`), research, decisions (ADRs) and metrics |
| `scripts/` | Audio fixtures and mixing, `load_test.py`, `scan-images.sh` (Trivy), `check-no-fakes.sh` |
| `tests/e2e/` | Playwright end-to-end tests |

## Known limitations (Phase 7)

- **Voice has not been run live** (no key during the build). Everything voice-related is proven against a test-only fake of the provider. Research items H1–H4 and H10 are open; see `docs/PHASES.md`.
  - H1: whether input transcription works over WebRTC, which voice grading and the spoken "yes" depend on. Tapping *Confirm change* always works.
  - H3: re-attach by `call_id`, which the provider doesn't document.
- Without a key, explanations ("Kaise nikala?") and open-ended answers are saved **unchecked**, so no objective can be *mastered* keyless. Progress says so plainly (ADR-0007).
- **Content:** all content is an **AI-drafted, unreviewed** set: one chapter each of Maths (Class 6 *Ganita Prakash* Ch 7), English (*Poorvi* Unit 2) and Science (*Curiosity* Ch 8), three objectives each. Hindi text and the Hindi phrase lists need a native-speaker review.
- **Keyless retrieval and transcripts:**
  - Doubts are matched by full-text search when there is no key. Hinglish questions in Latin script aren't matched until embeddings exist.
  - The child's words are purged after 30 days (SAFE-02). That may conflict with DPDP's 1-year log minimum (lawyer question, `docs/compliance.md`).
- **The parent assistant's spoken-figure check** flags a wrong number after it was spoken; it doesn't stop the audio. English number words above 99 are read only as digits.
- **Consistency** counts a slot as attended when any lesson of that subject ran that local day. Schedule history starts at Phase 6.
- **Rate limits** are per account. There is no trustworthy client IP behind the Next.js proxy, so a known email can be locked out of sign-in for 15 minutes by someone guessing (an accepted risk, see the threat model).
- **Deployment gaps:**
  - The stack doesn't terminate TLS. Deploy behind TLS and publish only the web port.
  - Encryption at rest, backups, monitoring and the incident runbook are deployment work (`docs/compliance.md`).
- **The service worker** caches only static assets, by design, so there is no offline mode.
- The UI is in English; the Hindi UI strings exist in the language pack but aren't wired in.
- Changing `API_INTERNAL_URL` requires rebuilding the web image, because Next.js resolves rewrites at build time.

## Blockers and open questions

See [docs/PHASES.md](docs/PHASES.md#blockers-numbered-whats-needed-and-from-whom).
