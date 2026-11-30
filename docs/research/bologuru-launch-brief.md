# BoloGuru public beta

Plan an adult-only public beta using Vercel Free, Supabase Free, and the user’s existing OpenAI API credit wherever feasible. Keep a practical low-cost alternative for the components that cannot reliably stay within free hosting limits. The user accepted this plan on 29 November 2026 and subsequently authorized the initial hosting feasibility checks. Deployment and spending are not authorized by that check.

## Agreed scope and preferences

Amendment, 30 November 2026: the owner explicitly requested demo credentials on the preview and public site. [ADR-0013](../decisions/0013-public-demo-access.md) supersedes this plan's earlier demo-account prohibition. Production retains its security settings, with shared demo staff read-only. Public launch and paid voice remain separate gates.

Later on 30 November, the owner explicitly authorized taking the site live and removing all Vercel deployment protection. The demo-enabled build is publicly accessible at `https://bologuru-beta.vercel.app`; the earlier private-access gate is superseded. Outstanding voice, content-review and operational checks remain documented as uncompleted; no paid voice activation or content approval was implied.

- This release is a personal, non-commercial experiment.
- Public registration for adult testers using fictional student profiles and their own voices. Real children are excluded, and existing synthetic-profile restrictions remain.
- Expect five adult testers in the first month. Five is a forecast, not an account or voice-access limit.
- Updated by owner instruction on 30 November 2026: remove the three-session weekly voice allowance for all users. The existing per-call duration limit remains; there is no five-person waitlist.
- Voice lessons will be available during scheduled testing windows. The website, signup and text learning remain available between voice windows. The owner will manually start and stop the worker through the Vercel dashboard. Exact windows remain to be set.
- Prefer Vercel Free for hosting and Supabase Free for the database. The user already funded OpenAI API usage. Use that already-funded credit as the beta’s funding source. No additional credit purchase is assumed; the available balance and remaining coverage will be confirmed before live testing. API consumption remains metered.
- Retain the existing OpenAI model and the selected English/Hindi default, with Hinglish only after the explicit button. No model switch or reduced session allowance has been chosen.
- Find an approach substantially below the earlier US$160/month proposal, which was declined.

## Accepted free-first design

| Component | Planned service | Boundary |
| --- | --- | --- |
| Next.js website | Vercel Hobby | Personal/non-commercial purpose is confirmed; verify account access and service quotas. |
| FastAPI API | Vercel Services (Beta) on Hobby | Validate packaging, database pooling, cookie/CSRF behavior, and reconnecting streamed events within request-duration limits. |
| Python voice worker | One 1 GiB Vercel Daemon (Public Beta), enabled only during testing windows | Owner starts before testing, confirms readiness, and stops after active calls finish. Scheduled-only availability and owner-operated start/stop are agreed. |
| PostgreSQL and pgvector | Supabase Free | 500 MB database, shared compute, five GB egress allowance; free projects can pause after inactivity. Use an appropriate pooled TLS connection. |
| Redis queue, events and leases | Upstash Free over native TCP/TLS | Additional required service. Measure command/connection usage; keep within its 500,000 monthly command allowance. The REST SDK does not replace the existing blocking queue client. |
| AI voice | Existing OpenAI account credit | Store the key only on the server. Preserve the current model initially and measure actual session costs. |

This design is a conditional free-hosting target, not a promise of unlimited or continuously available free service. Adult registration and text learning can remain available while voice is outside its testing window. Existing authoring, reporting, login, and lesson flows should remain intact.

### Why stopping the worker matters

Vercel Hobby allows 420 GB-hours of daemon memory each month; a 1 GiB daemon running continuously for 30 days consumes about 720 GB-hours. Vercel stops daemons when a quota is exhausted. The five expected testers’ agreed allowance totals 20 session-hours over four weeks. Starting the worker only around testing and maintenance windows could therefore fit comfortably within the memory allowance, but actual CPU, memory, overlap, idle time and extra users still need measurement.

Vercel explicitly supports setting all instance counts to zero and restoring them later through its dashboard, CLI, or API. This is manual scaling, not automatic queue-based wake-up. Voice testing windows are agreed. The owner will manually control startup and shutdown in the Vercel dashboard; automatic wake-up is outside the first-beta implementation. Worker readiness and a safe drain before shutdown are required for either operating method. A stopped worker must not restart simply because another deployment is promoted; deployment and override behavior must be verified.

Revision scheduling and transcript cleanup must not depend solely on voice-worker availability. Plan a separate bounded maintenance job if the worker is stopped between voice windows. Do not create fake traffic to bypass provider inactivity policies.

### Supabase fit

The existing database is PostgreSQL with pgvector, which Supabase supports. Keep the existing application authentication for this beta; moving to Supabase Auth is unnecessary additional work and is not proposed. Use session pooling or direct TLS connections for persistent services; serverless transaction pooling requires validating asyncpg prepared-statement settings and connection counts. Verify all Alembic migrations, extensions, seed operations and permissions on a disposable database before production.

Supabase Free has no assurance of production-level uptime and can pause after a week of inactivity. Measure database growth from content, embeddings, transcripts, reports and audit records. Back up reviewer content, approvals and audit history, not only curriculum files; test restoration.

## Documented fallback — separate approval required

If voice must work at any time, or the free worker experiment fails its limits/reliability tests, keep Vercel for the website and Supabase for PostgreSQL, and move FastAPI, the voice worker and Redis to one small paid virtual machine. DigitalOcean’s published Basic prices are $6/month for 1 GiB or $12/month for 2 GiB. Select only after measuring memory; the two-GB option provides more headroom. This is the server fee before taxes, optional backups, domain and continuing OpenAI usage. It is not an approved purchase.

This alternative adds server update, monitoring, TLS, private Redis and process-restart responsibilities. Reuse the existing containers rather than replace the voice architecture. A managed backend/worker host is another option if less operational work matters more than the smallest fee.

The user confirmed this beta is a personal, non-commercial experiment, matching the stated use category for Vercel Hobby. Recheck the hosting plan if the project becomes commercial. Hosting the frontend on the same paid virtual machine remains a fallback if Hobby is technically unavailable; measure capacity for all services before selecting its size.

## Accepted launch defaults

The user accepted these defaults with the whole plan on 29 November 2026. Provider feasibility, account settings and measured usage remain implementation checks.

- Use existing funded OpenAI credit; assume no new credit purchases or paid hosting upgrades. Before live testing, confirm the balance and set an application usage budget with a reserve for active calls. Issue a low-credit warning and block new voice sessions before the configured reserve is exhausted. Other applications sharing the OpenAI account must be considered when setting that budget.
- If free hosting quotas, the beta’s voice budget, or worker readiness are unavailable, pause new voice starts, show a clear availability message, and keep text learning available while its dependencies remain operational. Voice use depends on service availability, without an application weekly session allowance.
- Prepare the existing nine Class 6 objectives across Maths, English and Science in English and Hindi, with explicit Hinglish explanations. Publish only the content that passes teacher/native-language review and the production approval requirements; do not represent unreviewed drafts as released lessons.
- Validate up to five simultaneous calls as the initial load-test target. This is the initial capacity validation target, not a limit of five registrations. If the free setup cannot meet it reliably, report the measured limit and agree an alternative before inviting testers.
- Launch after the readiness checks pass rather than promise a calendar date. The owner chooses and announces voice-window dates/hours before the first testing session. These values should be configurable rather than hardcoded.
- Treat the paid server as a documented fallback only. A failed free-hosting gate triggers a review of that fallback; it does not authorize a purchase or paid upgrade.

## Implementation sequence

These are future implementation steps. Accepting the plan does not itself authorize deployment or spending.

1. **Prove the hosting path.** Confirm the personal/non-commercial hosting settings, service/daemon access and quotas. Test the existing Docker/API packaging and a minimum worker image. Validate the agreed scheduled-window design before falling back to paid persistent compute.
2. **Prepare Supabase.** Create isolated test and beta databases within the chosen plan’s limits, enable pgvector, test migrations and a source-content refresh, and preserve reviewer-authored edits. Establish a backup/restore procedure and correct connection pooling.
3. **Prepare production configuration.** Set strong secrets and server-only OpenAI credentials, retain the synthetic-profile restriction, disable demo accounts, serve only approved content and bootstrap the first admin securely. Define adult-only notices, password recovery and account support for the beta.
4. **Add the agreed usage controls.** Keep the existing 20-minute session duration limit, with no weekly session count limit (owner update, 30 November 2026). Do not charge a second session for reconnecting the same live lesson or for a failed start. Reduce unnecessary idle polling without weakening leases, grading, events or retention. Apply the accepted low-credit and free-quota pause policy.
5. **Connect and validate the hosted app.** Keep website/API authentication on one origin, verify streamed-event reconnection, configure native Redis, and rehearse worker start/readiness/drain/stop and maintenance jobs. Preview websites must not silently use the production worker or database; daemons currently do not run in preview environments.
6. **Pass release checks.** Test adult signup through onboarding, synthetic learner login, English/Hindi voice, explicit Hinglish, illustration narration, hints, tests, next lesson, parent reports and reviewer edits. Perform real 20-minute voice tests, interruption/recovery, quota enforcement and access-isolation checks. Measure actual credit use and resource consumption. Release only a teacher-reviewed and Hindi-reviewed content subset; exact lessons remain to be selected.
7. **Release and observe.** Publish the adult-only beta and its voice availability, verify health/cost dashboards and error reporting, and rehearse rollback plus database restoration. New registrations retain the same per-person allowance. Growth beyond free quotas triggers the pre-agreed budget/availability decision rather than an unapproved paid upgrade.

## Settings to confirm before live testing

These preflight tasks remain for the implementer and owner; their values have not been assumed:

- Available OpenAI credit and the resulting application budget/reserve. No new monthly budget needs to be chosen while using existing credit.
- Exact voice-window dates/hours to announce, and the owner’s access to the Vercel start/stop controls.
- Provider access, remaining free quotas, Supabase/Redis connection details and safe secret entry.
- Measured concurrent-call capacity, real 20-minute lesson cost, and which reviewed content variants are actually ready.

## Whole-plan approval

Accepted by the user on 29 November 2026: the preferred stack, usage and pause policy, launch defaults, implementation sequence and documented fallback. The user subsequently authorized the first feasibility step. Configuration schema validation and a Linux amd64 image build passed; runtime and migration checks were blocked by local Docker storage errors. See the [feasibility report](../metrics/free-tier-feasibility.md). The routine launch settings above remain preflight checks. A failed feasibility or quality gate returns to the owner before changing scope or incurring new charges. No public deployment or provider provisioning has occurred.

## Deferred

Real-child use and its required project compliance sign-off belong to a later release. Automatic worker wake-up is deferred because manual Vercel dashboard operation is chosen for the first beta. A cheaper OpenAI voice model remains an optional future choice, not agreed work. The previous Vercel Pro/Neon budget is superseded by the user’s free-first hosting direction.

## Additional feasibility findings

The owner subsequently authorized the Docker-free hosted validation path, completed CLI login and marketplace terms acceptance, and approved the protected initial build required by Vercel. The confirmed Hobby project now has successful remote builds and a protected database-connected Preview. Supabase Free migrations reached `0010`; repeated content refresh, prepared-query reuse and hosted API/database/Redis connectivity passed. The worker remains stopped with no OpenAI key, all content remains draft and full release checks remain pending. See [the setup guide](../deploy-without-local-docker.md) and [updated evidence](../metrics/free-tier-feasibility.md). No paid upgrade or public beta opening occurred.

The requirements researcher checked the requested free-first stack against current documentation. A five-person trial with roughly 20–40 worker hours, including startup and maintenance, appears plausible within Vercel daemon memory and Upstash command quotas, subject to measurement. This is a $0 recurring infrastructure target within free limits; it excludes metered OpenAI credit consumption, optional domains and any paid upgrade.

Before hosting, the lesson-event stream needs bounded connections and authoritative state recovery. Vercel Hobby request duration is 300 seconds, while the current Redis Pub/Sub stream can run indefinitely. Browser reconnection alone can lose events; a full 20-minute lesson must survive several reconnections without losing state or interrupting OpenAI audio.

The API must check worker readiness before creating a paid OpenAI call. Starting a call while the worker is stopped would waste credit and fail the lesson. Shutdown must wait for active calls to finish or be safely checkpointed. Worker duplication/lease handling and deployment overrides need rehearsal.

Free Supabase lacks automatic backups, so database export and restoration are part of launch readiness. Daily maintenance must continue between voice windows. Exact lesson-window start must not depend on a daily cron with imprecise execution time.

## Evidence and uncertainty

Official documentation checked 29 November 2026:

- [Vercel daemon quotas](https://vercel.com/docs/daemons/limits) and [stopping/scaling daemons](https://vercel.com/docs/daemons/managing-daemons#stopping-a-daemon).
- [Vercel Services](https://vercel.com/docs/services), [function duration limits](https://vercel.com/docs/functions/limitations), and [Hobby Terms](https://vercel.com/legal/terms#hobby-plan).
- [Supabase Free pricing and limits](https://supabase.com/pricing), [pgvector](https://supabase.com/docs/guides/database/extensions/pgvector), [database connection modes](https://supabase.com/docs/guides/database/connecting-to-postgres), and [Edge Function duration limits](https://supabase.com/docs/guides/functions/limits). Edge Functions do not replace the existing persistent worker.
- [Upstash pricing](https://upstash.com/pricing/redis), [native Redis compatibility](https://upstash.com/docs/redis/overall/compatibility), and [REST limitations](https://upstash.com/docs/redis/features/restapi).
- [DigitalOcean Basic server prices](https://www.digitalocean.com/pricing/droplets).

The source project needs Next.js, FastAPI, PostgreSQL/pgvector, Redis and the voice worker; see [the voice architecture decision](../decisions/0006-voice-runtime.md). Actual hosted compatibility, quota consumption, credit balance, model access, live audio quality and resource size are unverified. No accounts, application code, infrastructure or provider configuration were changed while preparing this plan.
