# BoloGuru

A voice-first, NCERT-aligned AI tutor for Indian students in Classes 4–10. It covers Maths, English and Science in English and Hindi, including Hinglish. The requirements are in [docs/SPEC.md](docs/SPEC.md).

> **Status: Phase 0 (verify and scaffold).** Only the infrastructure skeleton runs: a health and status page backed by real checks. There are no lessons, accounts or voice yet. Phase status lives in [docs/PHASES.md](docs/PHASES.md).

## Quickstart

```sh
git clone https://github.com/amitpant654/Bol-Guru.git && cd Bol-Guru
docker compose up --build
```

Open http://localhost:3000. You don't need a `.env`, manual migrations or manual seeding. Without `OPENAI_API_KEY`, the page shows **"Voice unavailable: OPENAI_API_KEY is not set on the server"**.

The only requirement is Docker with Compose v2 or later (tested with Docker Compose v5.1.3 and Engine 29.5.2).

## Demo credentials

None in Phase 0. Seeded demo accounts arrive in Phase 1 (AUTH-07).

## Architecture

```mermaid
flowchart LR
  B[Browser / PWA] -- "HTTP :3000 (same origin)" --> W[web<br/>Next.js]
  W -- "/api/* rewrite + server fetch" --> A[api<br/>FastAPI]
  A --> DB[(db<br/>Postgres 18 + pgvector)]
  A --> R[(redis)]
  WK[worker<br/>asyncio] -- heartbeat --> R
  M[migrate<br/>one-shot: alembic + seed] --> DB
  B -. "WebRTC audio (Phase 2)" .-> OAI[(OpenAI Realtime)]
  WK -. "sideband WebSocket (Phase 2)" .-> OAI
```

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
| `make test` | API and worker pytest (unit, plus integration against real Postgres and Redis), and web Vitest. No key needed. |
| `make test-e2e` | Brings the stack up, then runs Playwright (Chromium) against it |
| `make test-live` | Live provider tests. They need `OPENAI_API_KEY` and are skipped with a reason without it. |
| `make check` | Everything: the no-fakes scan, a gitleaks secret scan, `content-check`, ruff and mypy (API and worker), ESLint and `tsc --noEmit` (web), and all tests |
| `make content-check` | Content linter. In Phase 0 it parses every YAML and JSON file under `content/`. |
| `make down` | Stop everything and delete volumes |

Every `make` target runs its tools inside containers.

## Environment variables

Every variable has a default in `compose.yaml`, so `.env` is optional. [.env.example](.env.example) lists them all. "Phase 0" says whether the current code actually reads the variable. Variables marked "later" are passed through now so the table stays complete.

| Variable | Service(s) | Required | Default | Purpose | Phase 0 |
|---|---|---|---|---|---|
| `OPENAI_API_KEY` | api, worker | Only for voice, rubric grading and embeddings | *(empty)* | Server-side provider key. Never sent to the browser. | read by api (voice status) and live tests |
| `OPENAI_BASE_URL` | api, worker | No | `https://api.openai.com/v1` | Provider base URL | live tests only |
| `OPENAI_REALTIME_MODEL` | api, worker | No | `gpt-realtime-2.1` | Realtime speech model ([research](docs/research/openai-realtime.md#e-model-ids-and-recommended-defaults)) | read by api (voice status) |
| `OPENAI_REALTIME_VOICE` | api | No | `marin` | Output voice (recommended by OpenAI; Hindi quality not yet tested) | later |
| `OPENAI_TRANSCRIBE_MODEL` | api | No | `gpt-transcribe` | Input transcription used for grading | live tests only |
| `OPENAI_GRADER_MODEL` | api, worker | No | `gpt-6-luna` | Rubric grader (structured output) | live tests only |
| `OPENAI_EMBEDDING_MODEL` | worker | No | `text-embedding-3-small` | Content embeddings for pgvector | live tests only |
| `APP_ENV` | api, worker, migrate | No | `development` | `development` or `production` | read; no effect yet (DEP-04 is later) |
| `SECRET_KEY` | api | In production | `dev-only-insecure-secret-key` | JWT and CSRF signing | later |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | db (and the default `DATABASE_URL`) | No | `bologuru` / `bologuru` / `bologuru` | Database credentials | yes |
| `DATABASE_URL` | api, worker, migrate | No | Built from the `POSTGRES_*` values | SQLAlchemy URL (`postgresql+asyncpg://…`) | read by api and migrate |
| `REDIS_URL` | api, worker | No | `redis://redis:6379/0` | Redis | yes |
| `APP_TIMEZONE` | api, worker | No | `Asia/Kolkata` | Default profile timezone | later |
| `CONTENT_SERVE_MODE` | api | No | `allow_drafts` | `allow_drafts` or `approved_only` | later |
| `SEED_DEMO_DATA` | migrate | No | `true` | Seed synthetic demo accounts | later (the seed is a no-op) |
| `DEMO_PASSWORD` | migrate | No | `bologuru-demo` | Password for seeded demo accounts | later |
| `STORE_RAW_AUDIO` | api, worker | No | `false` | Raw audio retention (off) | later |
| `TRANSCRIPT_RETENTION_DAYS` | worker | No | `30` | Transcript purge window | later |
| `VOICE_MAX_SESSION_MINUTES` | api | No | `20` | Voice session cap | later |
| `WEB_PORT` / `API_PORT` | web / api (host ports) | No | `3000` / `8000` | Host ports | yes |
| `LOG_LEVEL` | api, worker, migrate | No | `info` | Logging level | yes |
| `API_INTERNAL_URL` | web | No | `http://api:8000` | API address used by the web server. It is also baked into the `/api/*` rewrite **at build time**. | yes |

## Repository layout

| Path | Contents |
|---|---|
| `api/` | FastAPI app (`app/`), Alembic migrations (`migrations/`), pytest suite |
| `worker/` | Async worker. Phase 0: Redis heartbeat only. |
| `web/` | Next.js App Router (TypeScript strict) with a PWA manifest. The status page is at `/`. |
| `content/`, `evals/` | Authored content and eval sets. Empty in Phase 0. |
| `config/pricing.yaml` | Provider prices with source URL and retrieval date (OBS-02) |
| `docs/` | Spec, phase status, research (`research/`), decisions (`decisions/`), metrics (`metrics/`) |
| `tests/e2e/` | Playwright end-to-end tests |

## Known limitations (Phase 0)

- Nothing user-facing exists beyond the status page: no auth, curriculum, lessons, voice or dashboards.
- The PWA has a manifest and icons but no service worker yet, so there is no offline support.
- Changing `API_INTERNAL_URL` requires rebuilding the web image, because Next.js resolves rewrites at build time.

## Blockers and open questions

See [docs/PHASES.md](docs/PHASES.md#blockers-numbered-whats-needed-and-from-whom).
