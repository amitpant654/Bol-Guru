# ADR-0001: Confirm the stack versions and choose the worker library

- Status: accepted for Phase 0; the sideband client is revisited in Phase 2 (see below)
- Date: 2026-11-27
- Evidence: [docs/research/docker.md](../research/docker.md), with every version from its primary registry, accessed 2026-11-27

## Context
CLAUDE.md §4 fixes the stack. The worker is an async Python process. It must:
- own long-lived realtime **sideband** WebSockets, one per live call, with a Redis single-owner lease (VOICE-05)
- run **scheduled jobs**: spaced revision (ENG-07), transcript retention purge (SAFE-02) and reports

CLAUDE.md asks for the worker library choice to be recorded here.

## Stack as pinned in Phase 0
Every version below is the latest stable release published before 2026-11-13.

| Layer | Pinned |
|---|---|
| Postgres + pgvector | `pgvector/pgvector:0.8.7-pg18-trixie` |
| Redis | `redis:8.10.3-alpine3.23` |
| Python | `python:3.14.10-slim-trixie` (see note) |
| API | FastAPI 0.162.5, Pydantic 2.14.3, SQLAlchemy 2.1.8 (asyncio) + asyncpg 0.32.0, Alembic 1.20.1, redis-py 8.1.0 |
| Web | Node `26.13.1-alpine3.24`, Next.js 16.4.6, React 19.3.1, TypeScript 6.0.3 (see note), ESLint 9.39.5 (see note) |
| Tests | pytest 9.2.0 + pytest-asyncio 1.5.0, Vitest 5.1.0, Playwright 1.65.0 (`mcr.microsoft.com/playwright:v1.65.0-noble`) |
| Lint and typecheck | ruff 0.17.5, mypy 2.4.1, `tsc --noEmit` |
| Python packaging | uv 0.13.8, with `uv.lock` committed |

Notes on the version choices:
- **Python 3.14, not 3.15:** PyYAML 6.0.3 has no cp315 wheel.
- **TypeScript 6.0.3, not 7:** typescript-eslint, via eslint-config-next, requires TypeScript below 6.1.
- **ESLint 9.39.5, not 10:** the React, import and a11y ESLint plugins only accept ESLint up to 9.

## Options for the worker
1. **arq.** Rejected. Its README says "maintenance only mode", and it pins `redis<6`, which conflicts with redis-py 8.
2. **Celery 5.7.** Rejected. It isn't async-native, and long-lived WebSocket ownership doesn't fit its task model.
3. **APScheduler.** The 3.11 line is stable, but the 4.x line (async-first) is still a pre-release.
4. **Taskiq 0.13 + taskiq-redis 1.2.4.** Async-native, actively maintained and compatible with redis-py 8. Adds a queue and broker abstraction.
5. **A plain asyncio process with redis-py.** No framework. Sidebands are tasks the process supervises. Scheduled jobs are periodic loops guarded by Redis locks (`SET NX PX`).

## Decision
- **Option 5 for Phase 0.** The worker is a plain asyncio process with redis-py. The only dependency it installs is `redis==8.1.0`, and it only writes a heartbeat.
- **Adopt Taskiq** only if a later phase needs real queue semantics (retries, fan-out, result storage) that a periodic loop can't meet. That would need its own ADR.
- **Sideband WebSocket client:** decided in Phase 2, after a live test. The candidates are:
  - openai-python's `client.realtime.connect(call_id=...)`, which gives typed events
  - `websockets` 17.4, which is a thin dependency

## Consequences
- The scheduling code is ours: a small loop with a Redis lock. It has to be tested, including the transcript purge test that SAFE-02 requires.
- Sidebands and jobs share one process, so a slow job can't block sockets as long as jobs stay async and bounded. Splitting them into two worker services later is a compose change only.
- The Next.js `/api/*` rewrite target is resolved **at build time**, from the `API_INTERNAL_URL` build arg, default `http://api:8000`. Changing it means rebuilding the web image.
