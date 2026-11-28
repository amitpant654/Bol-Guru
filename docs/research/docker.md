# Research: container images, package versions, CI actions, Compose features

- Accessed: 2026-11-27 (all sources below)
- Selection rule: use the latest **stable** release published **before 2026-11-13**, so it is at least about two weeks old. When a newer release exists, the tables name it in "Newer, excluded".
- Host toolchain, from local commands run on 2026-11-27:
  - `docker compose version` returned `Docker Compose version v5.1.3`. Upstream v5.1.3 was released on 2026-04-15 (https://github.com/docker/compose/releases).
  - `docker version` returned client and server `29.5.2`.
  - `docker buildx version` returned `v0.34.0-desktop.1`.
- Dates come from the upstream release record: PyPI upload time, npm `time`, GitHub release, python.org, nodejs.org or postgresql.org. Docker Hub `tag_last_pushed` records the last rebuild, not the first publication, so the tables label it as "pushed".

## 1. Docker images

| Item | Chosen tag | Release date | Source URL | Accessed |
|---|---|---|---|---|
| pgvector | `pgvector/pgvector:0.8.7-pg18-trixie` | pgvector 0.8.7: 2026-10-01 (CHANGELOG). PostgreSQL 18.7: 2026-11-12. Tag pushed 2026-11-12 | https://hub.docker.com/v2/repositories/pgvector/pgvector/tags?page_size=100 ; https://raw.githubusercontent.com/pgvector/pgvector/master/CHANGELOG.md ; https://www.postgresql.org/versions.json | 2026-11-27 |
| redis | `redis:8.10.3-alpine3.23` (moving tag: `redis:8.10-alpine`) | 8.10.3: 2026-10-26 (GitHub release). Alpine tag pushed 2026-11-11 | https://hub.docker.com/v2/repositories/library/redis/tags?page_size=100 ; https://api.github.com/repos/redis/redis/releases | 2026-11-27 |
| python | `python:3.15.2-slim-trixie` (moving tag: `python:3.15-slim-trixie`) | 3.15.0: 2026-10-09. 3.15.2: 2026-10-25 (python.org). Tag pushed 2026-11-24 | https://hub.docker.com/v2/repositories/library/python/tags?page_size=100&name=slim ; https://www.python.org/api/v2/downloads/release/?is_published=true&pre_release=false | 2026-11-27 |
| node (LTS) | `node:26.13.1-alpine3.24` (moving tag: `node:26-alpine`). Slim alternative: `node:26-trixie-slim` | Node 26 "Lithium" became LTS with v26.13.0 on 2026-10-28. v26.13.1 (security release): 2026-11-10 | https://nodejs.org/dist/index.json ; https://hub.docker.com/v2/repositories/library/node/tags?page_size=100&name=26 | 2026-11-27 |
| Playwright | `mcr.microsoft.com/playwright:v1.65.0-noble` | v1.65.0: 2026-11-05 | https://mcr.microsoft.com/v2/playwright/tags/list ; https://api.github.com/repos/microsoft/playwright/releases | 2026-11-27 |
| uv | `ghcr.io/astral-sh/uv:0.13.8` | 2026-11-12 | https://api.github.com/repos/astral-sh/uv/releases ; `https://ghcr.io/v2/astral-sh/uv/manifests/0.13.8` (HTTP 200) | 2026-11-27 |
| gitleaks | `zricethezav/gitleaks:v8.30.1`, which also exists as `ghcr.io/gitleaks/gitleaks:v8.30.1` | 2026-03-21 | https://hub.docker.com/v2/repositories/zricethezav/gitleaks/tags ; https://ghcr.io/v2/gitleaks/gitleaks/tags/list ; https://api.github.com/repos/gitleaks/gitleaks/releases | 2026-11-27 |

Notes:
- **pgvector variants.**
  - The tags `0.8.7-pg18`, `pg18` and `0.8.7-pg18-bookworm` share one digest (`sha256:38681dc6…`), so the unsuffixed tag is **bookworm**.
  - The `-trixie` tag is Debian 13 (`sha256:ab49524d…`).
  - PostgreSQL 19 reached GA on 2026-11-19, which is less than two weeks ago. `0.8.7-pg19[-trixie|-bookworm]` tags exist (pushed 2026-11-20) but are excluded.
  - The CHANGELOG lists pgvector 0.9.0 as "unreleased"; it drops PostgreSQL 13 and 14.
- **redis.** 8.12.0 was released on 2026-11-22 and is excluded. `redis:8-alpine` and `redis:alpine` already point to 8.12 (digest `5af80107…`), so pin `8.10-alpine` and not `8-alpine`.
- **python 3.15 wheels.** Each package below publishes `cp315` manylinux wheels for x86_64 and aarch64 (source: PyPI JSON files):
  - asyncpg 0.32.0
  - pydantic-core 2.50.4
  - uvloop 0.23.0
  - greenlet 3.5.6, needed by `sqlalchemy[asyncio]`
  - SQLAlchemy 2.1.8
  - websockets 17.4
  - httptools 0.9.0
  - MarkupSafe 3.0.4
  - hiredis 3.5.0
  - mypy 2.4.1

  The one gap is **PyYAML 6.0.3, which has no cp315 wheel**. PyYAML 6.0.4 (2026-11-20) has one. Choose one of these:
  - (a) Pin PyYAML 6.0.4 as a documented exception to the two-week rule.
  - (b) Use the fallback image `python:3.14.10-slim-trixie` (3.14.10 was released on 2026-10-25; every package above also has cp314 wheels).
- **node.** The `lts-alpine`, `lithium-alpine` and `alpine` tags share one digest with `26-alpine` (`sha256:6bd9ab43…`).
- **Playwright.** Match the image version exactly to `@playwright/test`. v1.65.1 (npm 2026-11-13T21:12Z) is on the cutoff boundary and is excluded, but `v1.65.1-noble` exists if you prefer it. `-jammy` and `-resolute` variants also exist.
- **uv.** Copy the binaries in a Dockerfile with `COPY --from=ghcr.io/astral-sh/uv:0.13.8 /uv /uvx /bin/`. The tag `0.13.8-python3.15-trixie-slim` also exists (HTTP 200). 0.13.9 (2026-11-17) and 0.13.10 (2026-11-24) are excluded.

## 2. PyPI (source: `https://pypi.org/pypi/<pkg>/json`, accessed 2026-11-27)

| Item | Chosen | Release date | Newer, excluded | Source URL | Accessed |
|---|---|---|---|---|---|
| fastapi | 0.162.5 | 2026-11-11 | 0.165.0 (2026-11-18) | https://pypi.org/pypi/fastapi/json | 2026-11-27 |
| uvicorn | 0.54.0 | 2026-09-25 | — | https://pypi.org/pypi/uvicorn/json | 2026-11-27 |
| pydantic | 2.14.3 (pins `pydantic-core==2.50.4`) | 2026-11-05 | 2.14.4 (2026-11-19) | https://pypi.org/pypi/pydantic/json | 2026-11-27 |
| pydantic-core (transitive) | 2.50.4 | 2026-11-05 | 2.50.5 (2026-11-19) | https://pypi.org/pypi/pydantic-core/json | 2026-11-27 |
| pydantic-settings | 2.16.2 | 2026-10-28 | 2.16.3 (2026-11-13) | https://pypi.org/pypi/pydantic-settings/json | 2026-11-27 |
| sqlalchemy | 2.1.8 (2.1.0 GA was 2026-09-24; the 2.0.x line is still patched, at 2.0.58) | 2026-11-04 | 2.1.9 (2026-11-16) | https://pypi.org/pypi/sqlalchemy/json | 2026-11-27 |
| asyncpg | 0.32.0 | 2026-10-06 | — | https://pypi.org/pypi/asyncpg/json | 2026-11-27 |
| alembic | 1.20.1 | 2026-10-22 | — | https://pypi.org/pypi/alembic/json | 2026-11-27 |
| redis (redis-py) | 8.1.0 | 2026-07-30 | 8.2.0 (2026-11-23) | https://pypi.org/pypi/redis/json | 2026-11-27 |
| httpx | 0.28.1 | 2024-12-06 | 0.29.0 (2026-11-26); 1.0.dev6 is a pre-release | https://pypi.org/pypi/httpx/json | 2026-11-27 |
| pytest | 9.2.0 | 2026-10-27 | — | https://pypi.org/pypi/pytest/json | 2026-11-27 |
| pytest-asyncio | 1.5.0 (requires `pytest>=8.4`) | 2026-11-12 | 2.0.0a1 is a pre-release | https://pypi.org/pypi/pytest-asyncio/json | 2026-11-27 |
| ruff | 0.17.5 | 2026-11-12 | 0.17.6 (2026-11-19) | https://pypi.org/pypi/ruff/json | 2026-11-27 |
| mypy | 2.4.1 | 2026-10-28 | — | https://pypi.org/pypi/mypy/json | 2026-11-27 |
| pyyaml | 6.0.3 on Python ≤3.14 / **6.0.4 on Python 3.15** (only release with cp315 wheels) | 2025-09-25 / 2026-11-20 | — | https://pypi.org/pypi/pyyaml/json | 2026-11-27 |
| types-PyYAML | 6.0.12.20261111 | 2026-11-11 | 6.0.12.20261122 | https://pypi.org/pypi/types-PyYAML/json | 2026-11-27 |
| websockets | 17.4 | 2026-10-30 | — | https://pypi.org/pypi/websockets/json | 2026-11-27 |
| uvloop (optional) | 0.23.0 | 2026-10-01 | — | https://pypi.org/pypi/uvloop/json | 2026-11-27 |
| arq | 0.28.0, **in maintenance-only mode** | 2026-04-16 | — | https://pypi.org/pypi/arq/json ; https://raw.githubusercontent.com/python-arq/arq/main/README.md | 2026-11-27 |
| taskiq | 0.13.0 | 2026-09-26 | — | https://pypi.org/pypi/taskiq/json | 2026-11-27 |
| taskiq-redis | 1.2.4 (requires `redis>=8.0.0,<9` and `taskiq>=0.13.0`) | 2026-09-28 | — | https://pypi.org/pypi/taskiq-redis/json | 2026-11-27 |
| apscheduler | 3.11.3. The 4.x line is still a pre-release: the latest is **4.0.0a6** (2025-04-27) | 2026-06-28 | — | https://pypi.org/pypi/apscheduler/json ; https://api.github.com/repos/agronholm/apscheduler/releases | 2026-11-27 |
| celery | 5.7.0 | 2026-11-05 | — | https://pypi.org/pypi/celery/json | 2026-11-27 |

Worker-library facts, for the worker ADR:
- **arq.** The README says: "**In maintenance only mode**: arq is in maintenance only mode, see #510". The last release is v0.28.0 (2026-04-16), and the last push to the repo was 2026-04-16. The repo is not archived and has 111 open issues (https://api.github.com/repos/python-arq/arq).
  - **arq 0.28.0 requires `redis[hiredis]<6,>=4.2.0`.** That range conflicts with redis-py 8.x.
- **taskiq.** The repo is active (last push 2026-11-24) and not archived (https://api.github.com/repos/taskiq-python/taskiq). taskiq-redis 1.2.4 is compatible with redis-py 8.1.0.
- **celery.** 5.7.0 adds the `redis` extra through `kombu[redis]`.

## 3. npm (source: `https://registry.npmjs.org/<pkg>`, using `dist-tags.latest` and `time`; accessed 2026-11-27)

| Item | Chosen | Release date | Newer, excluded / note | Source URL | Accessed |
|---|---|---|---|---|---|
| next | 16.4.6 (engines `node >=20.9.0`) | 2026-11-09 | — | https://registry.npmjs.org/next | 2026-11-27 |
| react | 19.3.1 | 2026-10-14 | — | https://registry.npmjs.org/react | 2026-11-27 |
| react-dom | 19.3.1 | 2026-10-14 | — | https://registry.npmjs.org/react-dom | 2026-11-27 |
| typescript | **6.0.3** | 2026-04-16 | `latest` is 7.0.2 (2026-07-08) but excluded: typescript-eslint, pulled in by eslint-config-next as `^8.56.0`, has peer `typescript >=4.8.4 <6.1.0` in both 8.72.2 and 8.74.0 | https://registry.npmjs.org/typescript ; https://registry.npmjs.org/typescript-eslint | 2026-11-27 |
| @types/react | 19.3.0 | 2026-09-09 | 19.3.3 (2026-11-25) | https://registry.npmjs.org/@types/react | 2026-11-27 |
| @types/react-dom | 19.3.0 | 2026-09-09 | — | https://registry.npmjs.org/@types/react-dom | 2026-11-27 |
| @types/node | 26.6.6 (matches the Node 26 runtime) | 2026-10-28 | 26.6.11 (2026-11-26) | https://registry.npmjs.org/@types/node | 2026-11-27 |
| eslint | **9.39.5** | 2026-07-10 | `latest` is 10.15.0 (2026-11-13); 10.14.0 predates the cutoff, but the peer ranges of eslint-plugin-react 7.37.5 (`…^9.7`), eslint-plugin-import 2.32.0 (`…^9`) and eslint-plugin-jsx-a11y 6.10.2 (`…^9`) stop at ESLint 9. The create-next-app 16.4.6 template uses `eslint: "^9"` | https://registry.npmjs.org/eslint ; https://raw.githubusercontent.com/vercel/next.js/v16.4.6/packages/create-next-app/templates/index.ts | 2026-11-27 |
| eslint-config-next | 16.4.6 (peer `eslint >=9.0.0`) | 2026-11-09 | — | https://registry.npmjs.org/eslint-config-next | 2026-11-27 |
| @eslint/eslintrc | **Not needed** (latest is 3.3.7, 2026-09-01) | — | eslint-config-next 16.4.6 exports native flat configs (`.`, `./core-web-vitals`, `./typescript`). The Next docs use `import nextVitals from 'eslint-config-next/core-web-vitals'` inside `defineConfig([...])` | https://registry.npmjs.org/@eslint/eslintrc ; https://nextjs.org/docs/app/api-reference/config/eslint | 2026-11-27 |
| vitest | 5.1.0 (peer `vite ^6.4.0 \|\| ^7 \|\| ^8`) | 2026-11-02 | 5.1.2 (2026-11-25) | https://registry.npmjs.org/vitest | 2026-11-27 |
| vite (peer of the two rows above and below) | 8.3.8 | 2026-11-11 | 8.4.0 (2026-11-26) | https://registry.npmjs.org/vite | 2026-11-27 |
| @vitejs/plugin-react | 6.3.0 (peer `vite ^8.0.0`) | 2026-11-09 | — | https://registry.npmjs.org/@vitejs/plugin-react | 2026-11-27 |
| jsdom | 31.0.0 (engines `^22.22.2 \|\| ^24.15.0 \|\| >=26.0.0`) | 2026-11-05 | 31.0.1 (2026-11-13) | https://registry.npmjs.org/jsdom | 2026-11-27 |
| @testing-library/react | 16.3.3 (peer `@testing-library/dom ^10.0.0`) | 2026-08-27 | — | https://registry.npmjs.org/@testing-library/react | 2026-11-27 |
| @testing-library/dom (required peer) | 10.4.2 | 2026-09-13 | — | https://registry.npmjs.org/@testing-library/dom | 2026-11-27 |
| @testing-library/jest-dom | 7.0.1 | 2026-08-09 | 8.0.0, a new major (2026-11-19) | https://registry.npmjs.org/@testing-library/jest-dom | 2026-11-27 |
| @playwright/test | 1.65.0 (must equal the MCR image tag) | 2026-11-05 | 1.65.1 (2026-11-13) | https://registry.npmjs.org/@playwright/test | 2026-11-27 |

## 4. GitHub Actions (source: `https://api.github.com/repos/<owner>/<repo>/releases` and `/git/ref/tags/<tag>`; accessed 2026-11-27)

| Item | Chosen | Release date | Commit SHA (for pinning) | Source URL | Accessed |
|---|---|---|---|---|---|
| actions/checkout | `v7` (v7.0.1) | 2026-07-20 | `3d3c42e5aac5ba805825da76410c181273ba90b1` | https://github.com/actions/checkout/releases | 2026-11-27 |
| actions/setup-node | `v7` (v7.1.0) | 2026-10-08 | `949feb2413d6458794dcd2491c4babbbce0c15c1` | https://github.com/actions/setup-node/releases | 2026-11-27 |
| gitleaks/gitleaks-action | `v3` (v3.0.0) | 2026-05-30 | `e0c47f4f8be36e29cdc102c57e68cb5cbf0e8d1e` | https://github.com/gitleaks/gitleaks-action/releases ; https://github.com/gitleaks/gitleaks-action/blob/master/README.md | 2026-11-27 |
| astral-sh/setup-uv | `v10.3.3`. There is **no moving `v10` tag**, so pin the full version or the SHA | 2026-10-28 | `68559e99cc807c1eb7e9238fd43a15bba460eec2` | https://github.com/astral-sh/setup-uv/releases ; https://api.github.com/repos/astral-sh/setup-uv/git/matching-refs/tags/v1 | 2026-11-27 |

- The moving major tags `v7` (checkout, setup-node) and `v3` (gitleaks-action) exist; confirmed via `git/matching-refs/tags/v`.
- **setup-uv.** The tags run from `v10.0.0` to `v10.4.0` with no bare `v10` tag. The README pins by SHA (`astral-sh/setup-uv@1db35dd… # v10.4.0`). v10.4.0 (2026-11-20) is excluded by the cutoff.
- **gitleaks-action licence.** The README says:
  - "`GITLEAKS_LICENSE` (required for organizations, not required for user accounts)".
  - "If you are scanning repos that belong to a personal account, then no license key is required."
  - Organizations need a **free** key from gitleaks.io.
  - Since v2.0.0 the action is no longer MIT-licensed; it uses a custom licence (LICENSE.txt).
  - v3 changes only the Actions runtime, from Node 20 to Node 24.

## Compose features

Sources (all accessed 2026-11-27). Docs are fetched as `<url>.md`.
- https://docs.docker.com/compose/intro/compose-application-model/
- https://docs.docker.com/reference/compose-file/services/ — `depends_on` and `healthcheck` now live on the workload-spec page; the services page links to it.
- https://docs.docker.com/reference/compose-file/workload-spec/
- https://docs.docker.com/reference/cli/docker/compose/up/
- https://docs.docker.com/reference/compose-file/profiles/
- https://docs.docker.com/reference/compose-file/interpolation/
- https://docs.docker.com/compose/how-tos/startup-order/
- https://docs.docker.com/reference/dockerfile/#healthcheck
- https://docs.docker.com/reference/compose-file/jobs/
- Release notes: https://docs.docker.com/compose/releases/release-notes/ now **redirects to** https://github.com/docker/compose/releases, read via the API.

### Supported features

| Feature | Docs say | Verified on host v5.1.3 |
|---|---|---|
| Default file name | "The default path for a Compose file is `compose.yaml` (preferred) or `compose.yml`". `docker-compose.y(a)ml` is accepted for backward compatibility. "If both files exist, Compose prefers the canonical `compose.yaml`." | yes (`compose.yaml` was used) |
| `depends_on.condition` | `service_started`, `service_healthy` and `service_completed_successfully`. Also `restart: true` (Compose 2.17.0+) and `required: false` (2.20.0+) | yes: `service_healthy` and `service_completed_successfully` |
| `healthcheck` | `test`, `interval`, `timeout`, `retries`, `start_period` and `start_interval`, given as durations. `start_interval` was "Introduced in Docker Compose version 2.20.2". The Dockerfile reference says `--start-interval` (default 5s) "requires Docker Engine version 25.0 or later", and the host runs 29.5.2 | yes. **Gotcha:** v5.1.3 rejects `start_interval` without `start_period` with the error `healthcheck.start_interval requires healthcheck.start_period to be set` |
| `up --wait` / `--wait-timeout` | `--wait`: "Wait for services to be running\|healthy". `--wait-timeout`: "Maximum duration in seconds to wait for the project to be running\|healthy" | yes. `up -d --wait --wait-timeout 60` exited 0 while a one-shot service had `Exited (0)` |
| profiles | Services without `profiles` are always enabled. The name regex is `[a-zA-Z0-9][a-zA-Z0-9_.-]+`. Targeting a service explicitly activates its profile. `--profile` / `COMPOSE_PROFILES` | yes. A service with `profiles: [tools]` is hidden unless `--profile tools` is passed |
| Nested interpolation | Supported forms: `${VARIABLE:-${FOO}}`, `${VARIABLE?$FOO}` and `${VARIABLE:-${FOO:-default}}`. `$$` gives a literal `$`. An unset variable with no default produces a warning and an empty string | yes. `${UNSET_A:-${UNSET_B:-nested-default}}` resolved to `nested-default` |

How these were verified: on 2026-11-27 I ran a throwaway `compose.yaml` in the session scratchpad with the cached `redis:7-alpine` image and `pull_policy: never`, then removed it with `down -v`. The Postgres `pg_isready` healthcheck in startup-order uses `$${POSTGRES_USER}` so that the container shell expands the variable, not Compose.

### Compose v5 notes (from GitHub releases)

- **v5.0.0 (2025-12-02):**
  - The project skipped 3.x and 4.x "to prevent (more) confusion with the obsolete docker-compose file versions 2.x and 3.x".
  - **The internal builder was removed: builds are delegated to Docker Bake**, which needs buildx (host has buildx v0.34.0).
  - Compose can now be used as an SDK.
- **v5.2.0 (2026-06-23):** a new reconciliation algorithm.
- **v5.3.0 (2026-07-02):** `pre_start` init containers. **Not available on host v5.1.3.**
- **v5.6.0 (2026-10-02):** partial support for a top-level `jobs:` element (manual jobs only).
- **v5.8.0 (2026-11-17):** scheduled jobs, which need Engine 29.10+ with the jobs extension.
  - The docs mark jobs **experimental**.
  - A service **cannot** `depends_on` a job.
  - **Not available on host v5.1.3.**
- **v5.7.2 (2026-11-17):** `--wait` streams logs.
- **v5.8.1 (2026-11-27):** fixes `--wait` and `service_completed_successfully` so they wait for every replica.
- **Consequence for the scaffold:** the docs describe Compose 5.8.x, but the host runs 5.1.3. Do not use `pre_start` or `jobs`. Use a one-shot `migrate` service with `depends_on: {migrate: {condition: service_completed_successfully}}`, as CLAUDE.md §3 already requires.

## Unverified

1. **PyYAML 6.0.3 on `python:3.15-slim`.** It has no cp315 wheel, so pip would build from the sdist. I did not test whether that succeeds without a compiler, or whether it falls back to pure Python. Avoid the question by pinning 6.0.4 or using Python 3.14.
2. **Whether vitest 5.1.0 needs a separate `vite` install.** vitest lists `vite` as an optional peer in `peerDependenciesMeta`. `@vitejs/plugin-react` 6.3.0 requires `vite ^8`, so install `vite@8.3.8` explicitly either way.
3. **ESLint 10 with eslint-config-next 16.4.6.** I inferred the ERESOLVE peer conflict from the published peer ranges. I did not run `npm install`.
4. **TypeScript 6.0.3 with Next 16.4.6.** Next declares no `typescript` peer, and the create-next-app template uses `^5`. I did not run `next build` or `tsc` against it.
5. **Python 3.15 runtime compatibility.** I checked wheel availability only. I did not import-test fastapi, starlette, SQLAlchemy or the other packages on 3.15.
6. **First publication dates of Docker tags.** The Hub API exposes only `tag_last_pushed`. Upstream release dates are used instead where available.
7. **Docs features beyond v5.1.3.** I verified on the host only the features marked "yes" above. Other options on the current docs pages may postdate v5.1.3.
8. **Compatibility between redis-py 8.1.0 and Redis server 8.10.** I found no compatibility matrix to check.

## Phase 1 additions (accessed 2026-11-27)

These were checked against the PyPI JSON API (`https://pypi.org/pypi/<pkg>/json`). Each pick is the latest stable release published before 2026-11-13.

| Package | Chosen | Release date | Notes |
|---|---|---|---|
| argon2-cffi | 25.1.0 | 2025-06-03 | `PasswordHasher` defaults to argon2id |
| pyjwt | 2.15.1 | 2026-09-28 | HS256 session tokens |
| jsonschema | 4.26.0 | 2026-01-07 | Draft 2020-12 validation of `content/` |
| pyyaml | 6.0.3 | 2025-09-25 | Moved from the dev group to runtime: the seed reads YAML |
| types-jsonschema | 4.26.0.20261006 | 2026-10-06 | dev only |
| email-validator | dropped | n/a | 2.3.0 was evaluated, but it rejects the reserved `.test` TLD used by the demo accounts. Email is shape-checked instead (ADR-0005). |

Also verified in practice: Compose v5.1.3 supports `build.additional_contexts`, which bakes `content/` into the api image. The stack built and seeded from a clean volume.

## Phase 2 additions (source: `https://pypi.org/pypi/<pkg>/json`, accessed 2026-11-27)
Rule kept: latest stable, not yanked, first uploaded before 2026-11-13.

| Package | Pinned | Released | Newer, not used | Used by |
|---|---|---|---|---|
| websockets | 17.4 | 2026-10-30 | — | api and worker sideband client; the test-only fake Realtime server |
| httpx | 0.28.1 (moved from dev to runtime) | 2024-12-06 | 0.29.0 (2026-11-26, too new) | `/v1/realtime/calls` relay, rubric grader, hangup |
| hypothesis | 6.170.15 | 2026-11-06 | 6.170.21 (2026-11-27, too new) | engine property tests (dev only) |

## Phase 7 update (2026-11-28): digests and scanners

- Every image above is now pinned by `tag@sha256` digest. The digests were resolved with `docker buildx imagetools inspect` on 2026-11-28 and are listed in `docs/research/security.md` §F.
- The scanner and audit versions (Trivy 0.76.2, pip-audit 2.10.1, @axe-core/playwright 4.14.0, axe-core 4.14.0) are recorded in the same file, §D.
- Postgres now builds from `db/Dockerfile`, a thin layer on the pinned pgvector image with Debian security updates. It runs as `postgres` without gosu (ADR-0011).
