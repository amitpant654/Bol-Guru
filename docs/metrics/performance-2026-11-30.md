# Reliability-first performance improvements

Scope: reduce avoidable course-page downloads and progress-query work without changing authentication, grading, saved progress, voice, or database connection limits.

## Findings and changes

- The original English and Science course PNGs total 5,997,715 bytes. Pre-generated WebP copies total 677,102 bytes (88.7% smaller), retaining the original 1536 × 1024 dimensions. The catalogue serves these files directly, preserving the workaround for the unavailable hosted image optimizer. Original PNGs remain available. Both new images were visually inspected.
- Student progress previously performed seven evidence queries per objective plus the curriculum query: 64 queries for nine objectives, excluding the authorized profile lookup. It now uses seven queries total, excluding that same profile lookup. Completion, attempts, recorded mastery, revision schedules and latest revision sessions are loaded in batches. PostgreSQL DISTINCT ON selects the latest revision per lesson.
- The existing pure mastery rule still computes the evidence summary; persisted mastery remains separate. Student and objective scope filters remain on evidence queries. No progress writes, cross-user cache, schema migration, connection-pool change or paid provider call is introduced.

## Validation

- Frontend: 74 tests, ESLint and TypeScript pass.
- Backend: 38 isolated tests pass, including new tests across 1, 9 and 40 objectives for query count, student filters, independent-answer rules, missing reasoning checks, hinted transfer answers, persisted mastery, completion, revision results and empty curricula. Ruff and strict mypy pass.
- Baseline public requests from this workstation: landing 2.41 s, login 0.80 s, health 5.26 s; synthetic Asha course home 0.89 s, progress 0.80 s and teaching material 0.53 s. These are single samples including network and possible cold-start time, not a performance guarantee.
- Docker-based integration tests are not run: the local Docker daemon remains unresponsive. Full live audio testing was not repeated; voice engine and connection settings are unchanged.

## Hosted verification and release

- Staged production deployment `dpl_9ZGwffK83aQHmf2kJJ31G586nbPb` reached Ready before promotion. Both demo students' progress, rewards and English/Hindi fraction material responses exactly matched eight responses saved from the previous live version. Both WebP files return valid `image/webp` data.
- Browser checks confirmed demo sign-in, all three loaded course covers (including both new WebP sources), progress charts and the lesson table, followed by sign-out. Database, Redis and worker health checks passed; voice remains configured.
- Four sequential warm Asha progress requests had medians of 0.573 s on the previous live version and 0.410 s on the staged version, approximately 28.5% lower. This small sample includes network latency and does not establish a site-wide speedup or cold-start guarantee.
- Promoted the tested deployment to the existing public URL, https://bologuru-beta.vercel.app. No migrations, provider keys, data, scaling or hosting region settings were changed.
- After promotion, all eight public-URL responses again exactly matched the pre-change baseline and both optimized images loaded. A deployment-scoped runtime error/fatal log query over the last ten minutes returned zero records. This is a short release check, not ongoing monitoring.
