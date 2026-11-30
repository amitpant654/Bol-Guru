# Hosted validation without local Docker

This path uses remote Vercel builds; Docker Desktop is not required on the owner's computer. It does not replace the existing Compose development workflow. The accepted beta scope and release gates remain in the [launch brief](research/bologuru-launch-brief.md).

30 November update: the owner requested public demo access. `PUBLIC_DEMO_ACCESS=true` and `SEED_DEMO_DATA=true` now enable the five synthetic logins in Preview and Production. Shared staff accounts are read-only, demo audit scope is restricted, and original child credentials remain fixed. This supersedes the initial no-demo configuration described in the hosting experiment below; see [ADR-0013](decisions/0013-public-demo-access.md) and [current demo verification](metrics/public-demo-access.md). The original hosting results below remain historical evidence.

Current demo sign-in links: [Production](https://bologuru-beta-lz0u036wc-amitpant239-2552s-projects.vercel.app/login) and [Preview](https://bologuru-beta-9two5n69r-amitpant239-2552s-projects.vercel.app/login). All five Production logins and sessions passed through the deployed HTTP API. Deployment authentication remains enabled.

Later on 30 November, the owner explicitly authorized public access without Vercel protection. The stable live address is [bologuru-beta.vercel.app](https://bologuru-beta.vercel.app), and its [sign-in page](https://bologuru-beta.vercel.app/login) offers the demo credentials directly. Vercel Authentication is disabled on Production and Preview; BoloGuru account permissions remain enforced. The protected-deployment descriptions below record the earlier validation setup. Voice and outstanding content-review checks remain incomplete.

Subsequent voice update: the owner approved all current lesson variants and authorized voice. Production now has the server key, a healthy worker and a successful real WebRTC audio test. The three-session weekly allowance and 20-minute call cap apply. See [the current activation report](metrics/voice-activation.md), including manual worker start/stop commands. Earlier no-key/draft-only descriptions below are historical.

## Prepared source

- `vercel.json` defines the Next.js website, container API and a stopped 1 GiB voice daemon. Vercel Services and Daemons are beta features; cloud acceptance still needs a real build.
- `Dockerfile.vercel` builds from the repository root, copies API sources, migrations, content and pricing configuration, and runs as a non-root user. Production defaults disable demo seeding and require approved content. A missing strong `SECRET_KEY` makes startup fail closed.
- The root `.dockerignore` allows only required backend build inputs. `.vercelignore` excludes local dependencies, environment files and test artifacts from CLI uploads. No source upload should include local secrets.
- Next.js keeps its existing same-origin Compose proxy locally. On Vercel, the top-level service routes own `/api/*`, preserving the prefix expected by FastAPI.

## Access checkpoint

The connected team is `amitpant239-2552s-projects` (`team_DCcpCn7lQi9beCTpdAoPDm2P`), on Hobby. Project creation through the connected Vercel tool returned HTTP 403. After the owner completed CLI login, the CLI confirmed the same team and OWNER role and created/linked `bologuru-beta` (`prj_gWxCYnEAhoVk6R3MDAEpddpf4OfQ`). The owner accepted the Supabase and Upstash marketplace terms, and both Free validation resources are created and connected to Preview.

Do not deploy an old Git revision: the current working tree contains substantial changes that have not been pushed. A direct source upload can validate the prepared files without pushing unrelated work or making the repository public. The CLI dry run found 379 files (8,070,739 bytes), all required deployment inputs, and no local environment, dependency, build or Git directories in the upload list.

Authentication is enabled for all deployments (`ssoProtection.deploymentType: all`), verified through the project API on Hobby. Separate initial-build and Preview signing secrets were generated without displaying their values. Provider credentials were injected by the integrations; the app's adapted `DATABASE_URL` was saved as a server-only Preview secret. CLI linking created an ignored `.env.local` containing its OIDC credential; it was excluded from the upload list. An initial `env run` loaded local environment files automatically; subsequent database checks ran from a clean temporary directory containing only the project link. Credential values were not printed.

The first preview attempt did not create a deployment: the CLI requires a new project's first deployment to use the Production environment. After owner approval, the protected initial build succeeded with `--prod --skip-domain`, no OpenAI key and no active worker. This initial shell has no database connection configured. A subsequent database-connected Preview build succeeded. No public beta opening, paid resource or upgrade occurred.

Marketplace discovery confirmed Supabase's `free` plan and Upstash Redis's `free` plan. After terms acceptance, setup succeeded for `bologuru-validation` (Supabase, `iad1`, resource `store_BKHlaj6sHzjS4xRR`) and `bologuru-validation-redis` (Upstash, `iad1`, resource `store_twsGIEznMsXCUJ6o`). Upstash creation explicitly set `autoUpgrade=false`, `prodPack=false`, `eviction=false`. Both target Preview only; live resource inspection confirms both are available on Free billing plans.

## Verified hosted result

[Protected Preview](https://bologuru-beta-h2bx2qc3o-amitpant239-2552s-projects.vercel.app) — deployment `dpl_86UvD4ducfGcX4KsuimChsUUgY2z`, state Ready. The exact final API and daemon images built remotely, including the public Supabase CA certificate. Preview build duration reported by Vercel: 41 seconds.

- The landing page returns title `BoloGuru` and its expected headline through authenticated tooling.
- `/api/health` reports database and Redis `ok: true`, no demo accounts and voice unconfigured. Overall status is `degraded` because the worker is intentionally stopped (`no recent heartbeat`). This is expected for this hosting check, not full voice readiness.
- `/api/auth/me` without an application login returns `Not signed in`. Unauthenticated external access redirects with HTTP 302 to Vercel Authentication.
- PostgreSQL 17.12 and pgvector 0.8.2 pass strict TLS connectivity. All migrations reached `0010`, prepared query reuse passed, and repeated source refresh preserved 9 objectives, 140 items and 262 variants. All 262 variants remain drafts; zero demo users were created. Production API and worker imports passed in the temporary Python 3.14 environment.
- The daemon image built successfully, but no daemon instances are active. CLI daemon listing is empty for the stopped configuration. Worker runtime behavior and voice remain untested.

The public beta still needs reviewed content, full authentication/onboarding flow checks, backup/restore, connection capacity testing, event recovery, usage limits, worker readiness/shutdown, scheduled maintenance and live voice evaluation. Do not turn on the worker or expose this as a completed beta based on these hosting checks alone.

## Environment checkpoint

Set the following in the isolated validation project's environment settings. Enter sensitive values through provider settings or an authenticated CLI prompt; do not put them in chat, source files or command arguments.

| Variable | Validation value or requirement |
| --- | --- |
| `APP_ENV` | `production` |
| `SEED_DEMO_DATA` | `false` |
| `CONTENT_SERVE_MODE` | `approved_only` |
| `STORE_RAW_AUDIO` | `false` |
| `SECRET_KEY` | Newly generated random secret, at least 32 characters; separate from local development |
| `DATABASE_URL` | Isolated Supabase database, SQLAlchemy `postgresql+asyncpg` URL; verify TLS and pool behavior before migration |
| `PGSSLROOTCERT` | `/config/supabase-ca.crt`, baked into the remote image; `DATABASE_URL` uses `ssl=verify-full` and the verified session pool on 5432 |
| `REDIS_URL` | Isolated native TLS Redis connection (`rediss://`), not a REST endpoint |
| `PORT` | `8000`, explicitly set for Vercel container ingress to match the image's fallback port |
| `OPENAI_API_KEY` | Leave unset for the first build and keyless checks; add only after worker readiness and allowance controls are validated |

Do not set `API_INTERNAL_URL` on Vercel to the Compose hostname. Do not share production data or credentials with a preview. The existing worker is intentionally stopped by `instances: {}`. Daemons do not run in preview environments, so a successful preview cannot establish voice-worker readiness.

## Validation sequence

1. Authenticate, create an isolated Hobby project, verify its team and enable deployment protection. Record the actual project ID before linking the repository root.
2. Set and verify environment variable names without printing secret values. Confirm provider plan limits and isolated data connections before any database write.
3. Upload the current source for a protected preview build. Inspect build logs and test the landing page and API routing. A successful build alone does not establish database or voice compatibility.
4. Run migrations against only the isolated Supabase database, verify pgvector, and rehearse content refresh and export/restore. Do not run the existing pytest suite directly against Supabase: its autouse fixture drops and recreates a `*_test` database using PostgreSQL administrator privileges.
5. Verify signup, onboarding, cookies/CSRF and authorized content access. The absence of reviewed content must remain visible; do not bypass `approved_only` to make the test look successful.
6. Complete the remaining event-recovery, worker-readiness, quota, shutdown and maintenance changes from the feasibility report before adding a live key or opening voice access. A protected production-environment rehearsal will be needed to validate daemons, separately from previews.

## Checks completed locally without Docker

- Frontend: 57 tests across 13 files passed.
- Typecheck and ESLint passed.
- Direct routing assertions passed for the unchanged Compose destination and the Vercel ingress path.
- Configuration validated against the official Vercel schema with zero errors. Ajv schema self-validation was disabled because the upstream schema declares draft-04 while including newer numeric `exclusiveMinimum` constraints; this is a configuration check, not proof of cloud acceptance.
- The final Dockerfile, including production defaults, dynamic port binding and the Supabase trust certificate, built successfully on Vercel for both API and daemon images. Hosted API database/Redis health checks passed; the worker remains stopped.

Remote builds, hosted migrations and keyless connectivity checks passed. No live OpenAI test was run. See the [feasibility report](metrics/free-tier-feasibility.md) and [Supabase evidence](research/supabase-hosted-validation.md) for the recorded limits.

## Primary documentation

Verified 29 November 2026: [Services configuration](https://vercel.com/docs/services/config-reference), [service routing](https://vercel.com/docs/services/routing), [container port resolution](https://vercel.com/docs/functions/runtimes/container#port-resolution), [daemon configuration](https://vercel.com/docs/daemons/config-reference), and [deployment source uploads](https://vercel.com/docs/rest-api/deployments/create-a-new-deployment).
