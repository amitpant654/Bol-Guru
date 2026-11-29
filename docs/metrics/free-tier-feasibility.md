# Free-tier hosting feasibility

Checked 29 November 2026. Scope: the first step of the accepted [launch plan](../research/bologuru-launch-brief.md). No deployment, provider provisioning or paid upgrade was performed.

## Result

Docker-free continuation has now passed protected Vercel builds, hosted API/Redis/database connectivity, Supabase migrations to `0010`, prepared-query reuse, repeated content refresh and production API/worker imports. The [database-connected Preview](https://bologuru-beta-h2bx2qc3o-amitpant239-2552s-projects.vercel.app) is Ready. Voice remains off, all content variants are drafts, and release/operational checks remain incomplete. This is not a public beta readiness sign-off. The table below preserves the initial local Docker experiment; current hosted results follow it.

| Check | Result | Evidence and limit |
| --- | --- | --- |
| Vercel access | Partial | Connected account can list its team. No matching BoloGuru project or local project link was found. The returned account metadata did not establish its billing plan, remaining quota or daemon entitlement. |
| Candidate configuration | Passed schema check | Temporary Services configuration for Next.js and a container API, same-origin routing, and a stopped 1 GiB voice daemon produced zero errors against the official Vercel JSON schema. This does not prove deployment or routing behavior. |
| Linux packaging | Build passed | A temporary repository-root Docker context built the existing API production target with `--platform linux/amd64`. It includes dependencies, content and config. Existing Compose-specific copy instructions were adapted only in the temporary Dockerfile. |
| API and worker runtime | Blocked locally | Starting the image failed with a Docker storage input/output error, before the import checks could run. No runtime success is claimed. |
| PostgreSQL 17 / pgvector | Blocked locally | Pulling the isolated test database image failed while extracting a layer with an input/output error. No migrations ran against it. Existing databases were not modified. |
| Supabase and Redis connections | Unverified | No live provider connections were configured or tested. Credentials were not read or printed. |
| Voice and costs | Unverified | No OpenAI calls or paid audio tests were made. Allowance enforcement, actual usage and concurrent-call capacity still need implementation and measurement. |

## Local test boundary

The temporary build context explicitly copied only API sources/lockfiles/migrations, content and config: 105 files, approximately 872 KB, with no `.env` files. No repository runtime files were changed for this experiment. The candidate image was named `bologuru-feasibility-api:local`.

Docker reported storage I/O failures during runtime and database checks. The host subsequently showed only about 120 MB free; a later reading showed about 3.7 GB free. The exact Docker failure cause is not established. Further downloads and runtime tests were stopped. Stalled diagnostic and image-cleanup commands were terminated. Removal of the temporary image is unconfirmed; no unrelated images, containers or volumes were pruned, and Docker was not restarted.

On the owner's requested retry, disk space had increased to approximately 6.5 GB. Docker remained unresponsive: a fresh `docker info` probe timed out after 15 seconds and was terminated. Runtime and migration tests could not start. Docker Desktop recovery is still required; the additional disk space alone did not resolve the blocker.

## Docker-free continuation

The owner authorized switching to hosted validation. The connected Vercel context now confirms that the selected team is on Hobby. A protected `bologuru-beta` project creation request returned HTTP 403 (connector permission denied); no project was created. No Supabase or Redis integrations were listed for this team. A CLI fallback is being prepared without changing the hosting plan.

Prepared `vercel.json`, a repository-root `Dockerfile.vercel`, source exclusion files, and Vercel-aware Next.js routing. The daemon defaults to zero instances. The exact final image is not yet rebuilt. Frontend verification without Docker passed: 57 tests in 13 files, TypeScript and ESLint. Direct Compose/Vercel routing assertions passed, and configuration validation found zero errors against the official schema (Ajv schema self-validation disabled for the upstream mixed-dialect schema). No hosted build or migration has run. The [setup guide](../deploy-without-local-docker.md) records the concrete environment and remaining gates.

The owner completed CLI login. It verified OWNER access to the same Hobby team and created/linked `bologuru-beta` (`prj_gWxCYnEAhoVk6R3MDAEpddpf4OfQ`). Authentication on all deployments is enabled and verified. Preview production-safety settings and a new signing secret are saved; no OpenAI or database credentials were added. Upload dry-run inspection found 379 files (8,070,739 bytes), required inputs present, and no local secret/dependency/build/Git directories. The preview deploy command stopped before deployment because the first deployment must use the Production environment. Approval for a protected first build is pending. Supabase and Upstash resources are not yet created.

CLI marketplace metadata confirms both requested providers offer a `free` billing plan. Creation requests explicitly selected those plans. Upstash automatic upgrade, paid production pack and eviction were explicitly disabled. Both installations stopped at `integration_terms_acceptance_required`; the owner must accept the providers' terms before resources can be created. No paid plan, resource or deployment was created by those attempts.

## Completed hosted checks after owner approvals

The owner accepted both providers' marketplace terms and approved continuing the protected initial build. Supabase Free `bologuru-validation` and Upstash Free `bologuru-validation-redis` were created and connected to Preview. Live resource inspection confirms both are available on Free plans. The Upstash creation request explicitly disabled paid auto-upgrade, production pack and eviction. No OpenAI key was added and no paid provider calls were made.

| Check | Result |
| --- | --- |
| Initial protected remote build | Ready: `dpl_F18cgVaUhuk6ef2SNagbLzpJcbip`, Production environment required for the first deployment, `--skip-domain`, all-deployment authentication retained. This initial shell has no database configuration. |
| Database-connected Preview | Ready: `dpl_86UvD4ducfGcX4KsuimChsUUgY2z`; Vercel reports 41 seconds build duration. Next.js, API image and daemon image built remotely without local Docker. |
| Public access protection | Unauthenticated external request returns HTTP 302; authenticated CLI request loads the BoloGuru landing page. All-deployment Vercel Authentication is enabled. |
| Hosted API | `/api/health`: database and Redis `ok: true`, `demo: null`, voice unconfigured. Overall `degraded` is expected while the worker is stopped. `/api/auth/me` without an app session returns `Not signed in`. |
| Database compatibility | PostgreSQL 17.12, pgvector 0.8.2; certificate and hostname verification enabled using the public Supabase CA. Initial public schema was confirmed empty. All migrations reached `0010`; repeated prepared queries passed over session pooling on 5432. |
| Source-content refresh | Two successive refreshes preserved 9 objectives, 140 items and 262 variants; stored variants count is 262 and users count is zero. No demo accounts or approvals were manufactured. |
| API/worker imports | Passed in an isolated Python 3.14.7 environment with the pinned lockfile, production settings, local authored content and OpenAI disabled. The temporary harness initially failed after migration/refresh because its `app` alias was overwritten by a module import; correcting the alias and rerunning verification passed. |
| Worker | Image built, zero active instances. No attach, drain, reconnect, concurrent-call or voice test was run. |
| Local checks | Environment documentation/Compose contract check passed; content validation found zero errors; `git diff --check` passed. Earlier frontend results remain 57 tests, typecheck and lint passed. |

The first TLS attempt using only system roots failed verification. Adding Supabase's public CA resolved it without disabling certificate or hostname checks. The final image includes that certificate. See [verified connection details](../research/supabase-hosted-validation.md) and the [operating guide](../deploy-without-local-docker.md).

Remaining gates: connection scaling, backup/restore, full hosted signup/onboarding and authorization flows, approved teaching content, event recovery, server usage/credit controls, worker readiness/drain/maintenance and live 20-minute/five-concurrent-call measurements. No public release or paid upgrade was performed.

## Changes required before hosted validation

1. **Deployment packaging and routing.** Add a reviewed root-context build configuration. Existing Dockerfiles depend on Compose additional build contexts. Replace the website's Compose-only API address with verified Vercel service routing, preserve one-origin authentication, and verify container port binding. A schema-valid candidate is not sufficient evidence for these behaviors.
2. **Database connections.** Verify Supabase TLS, pool mode and asyncpg prepared-statement behavior separately for serverless API requests, persistent worker connections and migrations. Run migrations and content refresh against an isolated database, preserving reviewer edits. Confirm pgvector privileges and rehearse export/restore.
3. **Lesson recovery.** Bound the current indefinite Redis Pub/Sub event stream to the hosting request limit. Reconnect with authoritative lesson state so a 20-minute lesson cannot lose progress between connections. Test this through the hosted ingress.
4. **Voice readiness and shutdown.** Check a fresh worker heartbeat before creating a paid OpenAI call. Rehearse manual start, readiness, active-session drain and stop. The existing call-start route creates an OpenAI call before queuing worker attachment.
5. **Usage and maintenance.** Add the accepted three-session weekly allowance, 20-minute duration and credit/quota pause rules. Separate required retention and other maintenance from voice windows; stopping the existing worker also stops its periodic jobs. Measure Redis commands, memory and CPU rather than assuming free limits will suffice.

## Remaining feasibility gates

- Local Docker recovery is optional: subsequent Docker-free API/worker imports, hosted PostgreSQL migrations and remote builds passed. No existing local project data was removed.
- The Vercel Hobby plan and Supabase/Redis Free resources are now confirmed. Measure remaining quotas and actual connection capacity before opening the beta. No paid upgrade is authorized.
- After the required code changes, validate a hosted build and same-origin sessions; test event reconnection, worker operation and migration/restore behavior.
- Before release, run the accepted five-concurrent-call and full 20-minute voice checks using the existing credit, then measure resource and credit use. These checks were not part of the completed build test.

## Primary references

- [Vercel Services configuration](https://vercel.com/docs/services/config-reference), [daemon configuration](https://vercel.com/docs/daemons/config-reference), and [official configuration schema](https://openapi.vercel.sh/vercel.json).
- [Python runtime support](https://vercel.com/docs/functions/runtimes/python), [function limits](https://vercel.com/docs/functions/limitations), and [daemon limits](https://vercel.com/docs/daemons/limits).
- [Supabase database connections](https://supabase.com/docs/guides/database/connecting-to-postgres) and [pgvector extension](https://supabase.com/docs/guides/database/extensions/pgvector).

Provider documentation supports the proposed design; the uncompleted runtime and account checks remain explicit launch gates.
