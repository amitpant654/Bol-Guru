# Phase status

### 2026-11-30: Removed weekly voice-session allowance

- Owner requested removal of the three-session weekly voice restriction. Both student and parent assistant starts now ignore previous weekly usage and do not charge weekly counters. The "Voice resets on Monday" denial path was removed.
- Retained the existing short reservation against duplicate starts of the same session, including token-checked release after success/failure and expiration after a crashed start. Existing voice duration, hourly throttling and worker readiness behavior are unchanged.
- Six isolated tests pass, covering 20 sequential starts, 20 concurrent distinct starts, failed-start retry, duplicate pending starts, development mode and missing-worker readiness. Ruff and strict backend mypy pass. Deployment `dpl_FPnW1vBZGc1jTGsVJtFs7CadmqDQ` is Ready and assigned to `bologuru-beta.vercel.app`. A live audio call was not repeated.

### 2026-11-30: Reliability-first performance improvements

- Reduced the two raster course covers from 6.0 MB to 0.68 MB combined using pre-generated WebP at the original dimensions. Retained original artwork files and direct static image serving.
- Replaced per-objective student progress queries with seven batch queries, preserving student scope, the existing mastery rule, recorded mastery and revision behavior. No migration, shared user-data cache, connection-pool change or voice-engine change.
- Validation: 74 frontend tests and 38 isolated backend tests pass, plus frontend ESLint/TypeScript and backend Ruff/mypy. Staged production responses for both demo students exactly matched eight pre-change progress/reward/material responses. Browser course-image, sign-in, progress-table/chart and sign-out checks passed. Database/Redis/worker health passed and voice remained configured.
- A four-request warm comparison measured progress median 0.573 s before and 0.410 s after; this is a small network-inclusive sample. Tested deployment `dpl_9ZGwffK83aQHmf2kJJ31G586nbPb` was promoted to the public URL. Docker integration and full live audio tests were not repeated. Details: [performance measurements](metrics/performance-2026-11-30.md).

### 2026-11-30: Docker submission entry point

- Added `docker-compose.yml` as a symbolic link to the existing `compose.yaml`, preserving the original Compose contract and one source of configuration. The explicit command is `docker compose -f docker-compose.yml up --build`; the web service maps port 3000 by default and runs the actual Next.js application.
- Kept the existing optional `.env.example` and all startup defaults. API and web build contexts now exclude `.env` and `.env.*`, while retaining `.env.example`. README documents both startup commands.
- Validation: Docker Compose v5.1.3 resolves both entry files to identical configurations with `--env-file /dev/null` and no inherited application settings. Verified the web runtime target, port 3000 mapping, empty provider key and enabled automatic demo seeding. Whitespace checks pass.
- Runtime verification not run: Docker daemon access first returned a socket permission error; an approved retry remained unresponsive and was interrupted. No existing containers or volumes were altered. A clean build and browser check still require a responsive Docker daemon.

### 2026-11-30: Student progress charts and learning rewards

- Replaced the student progress card grid with a seven-day practice/correctness graph and accessible daily table, subject mastery bars, and a lesson table separating material coverage, independent practice and verified mastery. The Study page includes a compact rewards banner linking to the dashboard.
- Student-scoped `/api/student/activity` derives points, levels, streaks, weekly goals and badges from persisted practice attempts and verified mastery. Rules: 10 XP per distinct question attempted, 10 for its first correct solution, 100 per mastered skill; each 100 XP advances a level. Repeated questions and idle time earn no extra points. Three practice days form the weekly goal; breaks are encouraged after completing it. Longest historical streak preserves an earned consistency badge.
- Dates use the student's stored timezone. Unchecked answers never count as correct; no-data accuracy is null. Assessment attempts are excluded from reward/accuracy totals so active tests do not leak correctness. Rewards remain separate from mastery and do not modify learning records.
- Validation: 74 frontend tests, six standalone backend reward tests, frontend TypeScript/ESLint, changed backend Ruff/mypy and whitespace checks pass. Tests cover timezone boundaries, retry farming, empty/pending/future data, retained badges and coverage-versus-mastery presentation. No database migration or paid provider call is required. Docker unavailable locally.
- Production deployment `dpl_FQByww1ApWfeFYuX7FFphsdzvLu1` was confirmed Ready on the stable public alias. Live account verification (`/private/tmp/bologuru-verify-rewards.py`) was not executed: automatic approval review failed because its usage limit was reached, not because the action was determined unsafe. No alternative network/browser route was used to bypass the check. Live endpoint/role-isolation and visual verification remain pending.

### 2026-11-30: Broken course cover images

- Confirmed the original English/Science PNG cover URLs return HTTP 200 with valid PNG data, while their `/_next/image` optimization URLs return HTTP 404 HTML on the hosted Services deployment. The Maths SVG already loads directly.
- Course-card images now use Next Image's `unoptimized` option, preserving layout while loading the bundled original assets directly. No replacement artwork or external hosts are needed.
- Course catalogue tests, frontend TypeScript/ESLint and whitespace checks pass. Production/browser image verification follows deployment.
- Deployment `dpl_6Yt4voLHLB6cHnW6XyGmWod6syXT` is Ready on the stable public site. Browser verification using Asha confirms all three cover images have `complete=true` and nonzero natural widths, with direct `/courses/...` sources. Screenshot verification shows the English cricket scene, Maths fraction bars and Science evaporation scene all visibly rendered.

### 2026-11-30: Explain concepts instead of reading notes

- Replaced the voice prompt's verbatim-authored-text restriction with source-grounded teaching: explain meaning and reasons in simple conversational language, unpack worked steps, and use illustration captions as context rather than reciting them. Numbers, equations, quoted course sentences and unanswered questions remain exact; unsupported facts/examples and ungraded verdicts remain disallowed.
- Applied the delivery guidance to English, Hindi and explicit Hinglish, explanation-only sessions and the worker opening. Test questions retain their exact-wording policy.
- Validation: 30 isolated engine/worker/prompt tests pass, plus changed backend Ruff/mypy and whitespace checks. No frontend changes; no new model, API or credential. Delivery instructions verified by tests; a live audio quality/listening test was not run.
- Production deployment `dpl_3qvKkFpFSvErdRymYAey4M9sTTTr` is Ready on the stable public site. The active voice daemon reports that exact deployment with one ready instance; health is OK and voice configured. Existing calls need to stop/restart to use a freshly configured session.

### 2026-11-30: Voice explanation above material, practice below

- The teaching reader now opens with an Explain lesson by voice control using the existing server-key OpenAI Realtime connection, followed by the illustrated notes. It includes streamed captions, pause/resume, next-part and stop controls, and highlights the currently explained block/step.
- A separate explanation-only engine path walks through approved explanations and worked examples; it rejects grading, tests and diagnostic routing. The worker's opening reads the first explanation instead of skipping to a diagnostic. Existing locale, illustration captions, worker readiness, call allowance and timeout behavior are reused.
- Explanation sessions are excluded from practice-resume selection and journey checkpoint selection, preserving prior question progress. The bottom action is Practise by voice and opens the existing practice tutor, with chapter tests still available below.
- Validation: 70 frontend tests, 25 isolated engine/worker tests, frontend TypeScript/ESLint and changed backend Ruff pass. Targeted mypy passes for engine, voice route, realtime, sideband and journey; service.py retains the five existing verdict-type errors outside this change. No new model, credential or provider API was introduced. Live paid audio not rerun for this change; browser placement verified on the deployment below. Docker remains unavailable.
- Deployment `dpl_4QcSZ4F4wb2wS7dxd8edYsyHrPHW` is Ready on the stable public alias. The live browser shows enabled Explain lesson by voice above all teaching blocks and Practise by voice below the worked example. The voice daemon reports this exact deployment ID and one ready instance; health confirms database, Redis, worker and voice configured. No microphone call was started during the placement check.

### 2026-11-30: One course entry button

- Every available course card now has one Start learning action, including courses already started. It opens the next available lesson's illustrated teaching material.
- Removed the separate Teaching material and Read illustrated notes links from course cards. Course contents remain a readable outline; lesson navigation and the chapter challenge are inside the teaching page alongside tutor practice.
- Validation: 68 frontend tests, TypeScript, ESLint and whitespace checks pass. No backend or content changes.
- Production deployment `dpl_Gp6TdGxdqi1XLiJsKtyv1xrvRmFa` is Ready on the stable public site. Browser verification confirms one Start learning link per Kabir course, with no separate material links; clicking it opens the illustrated notes and retains practice/chapter challenge inside.

### 2026-11-30: Illustrated course teaching material

- Added a read-only teaching page for every available objective at `/student/material/{objectiveId}`. It renders approved explanations and worked examples, including canonical illustrations, captions, full steps, English/Hindi selection, a section index and navigation between lessons in the subject.
- New learning starts at the teaching page before practice. Existing lessons retain a prominent Teaching material link. Course contents are expanded and each lesson has a Read illustrated notes link; resumed practice keeps its checkpoint.
- The authorized material API now includes typed teaching blocks, with the original grade/subject and content approval checks retained. Reading does not submit attempts or fabricate learning progress.
- Validation: 68 frontend tests, 3 standalone backend checks, frontend TypeScript/ESLint and changed backend Ruff/mypy pass. Content coverage confirms every one of the nine pilot objectives has teaching text, at least one actual illustration file and both English/Hindi captions. No new paid voice call; Docker unavailable locally.
- Live coverage on the stable public site verifies all 30 lesson/language combinations: Asha's nine available lessons and Kabir's six, each in English and Hindi, including successful authenticated SVG fetches. Browser/screenshot verification confirms Kabir's visible course links, explanations, worked examples, illustration, caption and English/Hindi switching.
- During the initial concurrent coverage run the database health probe timed out and some image requests failed. Production now releases idle SQLAlchemy clients using `NullPool` (local Compose unchanged); the final sequential coverage run passes and health returned HTTP 200 with database/Redis/worker healthy. This is functional coverage, not a concurrency/load certification. See `docs/research/hosted-database-pooling.md`.
- Final production deployment: `dpl_52U7mLphxHdjHNTUikHM1udT21pg`, Ready at `https://bologuru-beta.vercel.app`.

### 2026-11-30: Kabir demo course availability

- Root cause: Kabir's original demo fixture used Class 4, but this pilot has only Class 6 content. Changed the fixture to Class 6 for new databases and corrected only the existing synthetic `kabir-demo` profile through the authorized guardian API (audited `student.updated`). Kept credentials, subject preferences and schedules.
- Live verification: authenticated as Kabir; `/api/student/me` returns Class 6 and six skills. Browser verification on the stable public site displays English and Maths course cards, each with three lessons, and a working lesson link. Source Ruff and whitespace checks pass. No Class 4 content was invented; ordinary Class 4 profiles remain correctly marked as awaiting content.
- The hosted profile fix is immediate and requires no app deployment. Existing database seeding remains insert-only for profile preferences, so it preserves guardian edits.

### 2026-11-30: Contextual fraction illustrations

- Teaching questions and worked examples now include original SVG fraction bars derived only from fractions explicitly present in the served prompt. Equal whole sizes and shaded numerator pieces make the quantities visible without calculating the requested answer.
- English/Hindi captions describe the exact diagram and are included in the voice tool's permitted speech. Existing authored illustrations take priority. Assessment questions do not receive these teaching aids.
- Validation: 66 frontend tests pass; 6 standalone backend tests pass without accessing the database; frontend TypeScript/ESLint and backend Ruff pass. Mypy passes for the new visual helper and voice tools; checking `tutor/service.py` still reports its five existing verdict-type errors outside this change. Paid audio not rerun; Docker unavailable locally.
- Deployment `dpl_3HjxQQV7LxL1K7jAFXeAtJdgyE5y` is Ready on the stable public alias. Browser/screenshot verification on Asha's actual equivalent-fractions lesson shows the 1/2 shaded bar and matching caption below the current question. Worker and voice health remain healthy. No answer submitted.

### 2026-11-30: Visible content during voice lessons

- Current questions remain visible while students give answers, explain reasoning, or confirm; a safe manifest prompt restores the question after a resumed reasoning checkpoint.
- Tutor audio transcripts now stream into a separate explanation card, including during questions. Authored explanations, illustration captions and highlighted steps remain driven by backend lesson state.
- The voice event connection refreshes the authorized lesson view on open/reconnect; older snapshots cannot replace newer content.
- Validation: 63 frontend tests pass, including a page-level voice regression covering streaming captions, reasoning, illustrated transitions and reconnect recovery; TypeScript and ESLint pass. Paid live audio has not been rerun for this display change. Docker remains unavailable locally.
- Production deployment `dpl_2yBUQKkdn41r5o2kNgjxq1XbKMvU` is Ready and serves `https://bologuru-beta.vercel.app`. Health confirms voice configured and worker/Redis healthy. Browser verification with Asha on the stable host restored the equivalent-fractions question; no answer or score was submitted. The voice-specific transitions were verified in the automated page test, not a new paid call.

Claude Code updates this file at the end of every phase. A phase is "done" only after its exit gate passes and the audit prompt finds nothing blocking.

| Phase | Status | Git tag | Report |
|---|---|---|---|
| 0 Verify and scaffold | exit gate passed locally (2026-11-27) | `phase-0` | Phase 0 report (in session) |
| 1 Auth, curriculum and bilingual material | **done**: owner signed off 2026-11-28 | `phase-1` | Phase 1 report (in session) |
| 2 Live Maths voice and grading | **partial**: keyless exit-gate items pass locally (2026-11-28); live voice not run (no key yet) | | Phase 2 report (in session) |
| 3 Remediation and material viewer | **keyless exit gate passed locally (2026-11-28)**; the `@live` mastered/voice checks wait on the key | | Phase 3 report (in session) |
| 4 English and Science | **keyless exit gate passed locally (2026-11-28)**; rubric-tier, accent-audio and voice checks wait on the key | | Phase 4 report (in session) |
| 5 Bilingual robustness and recovery | **keyless exit gate passed locally (2026-11-28)**; live audio/recovery checks wait on the key | | Phase 5 report (in session) |
| 6 Parent dashboard and voice assistant | **keyless exit gate passed locally (2026-11-28)**; the `@live` SCN-PARENT-01/02 voice checks wait on the key | | Phase 6 report (in session) |
| 7 Security, testing and deployment | **keyless exit gate passed locally (2026-11-28)**; final proof from a clean clone without a key; the voice half waits on the key | | Phase 7 report (in session); `docs/spec-coverage.md`, `docs/metrics/phase-7.md` |

## Class 6 pilot implementation

Owner approved the pilot improvement plan. The interface now includes guided setup, Today recommendations, subject journeys, focused lesson activities, persistent language preferences, weekly parent summaries, and reviewer lesson previews. Optional subject priority is migration 0009. Existing broad-grade API compatibility remains available for stored profiles and callers.

Verification and remaining work are recorded in `docs/metrics/class-6-pilot.md`. Teacher review, native Hindi review, live voice evaluation and a real learner pilot require external participation.

## Current phase

30 November demo-table reliability fix: login metadata is now served independently of health checks, with visible loading/retry behavior. The live Chrome check simulated a failed metadata request and an unavailable health endpoint, then verified all five rows and Asha autofill after retry. Production deployment `dpl_CNo1s51L9QusF4inSafqJR4V96bc` is Ready; voice and worker remain healthy. Verification: 61 frontend tests and 13 backend policy tests, typecheck, lint and targeted Python checks passed. See [demo verification](metrics/public-demo-access.md).

30 November voice activation: the owner approved all current lesson content and requested voice on. All 262 language variants now have owner approval and per-variant audit records. The production OpenAI secret is configured, and one healthy 1 GiB worker is running. Production health is fully `ok`; a real WebRTC call returned 201, received audio, and stopped successfully. Weekly session limits, failed-start/reconnect handling and worker readiness are checked server-side. Six targeted tests passed. Longer live-quality/concurrency checks and existing unrelated type errors remain open. See [voice activation evidence](metrics/voice-activation.md). The owner-operated testing-window plan still applies.

30 November public-access update: the owner authorized removing Vercel protection from all deployments and going live. The verified demo-enabled Production build was promoted to [bologuru-beta.vercel.app](https://bologuru-beta.vercel.app). Unauthenticated sign-in pages now return HTTP 200 instead of redirecting to Vercel. Demo credentials are available publicly; app authorization and shared-staff restrictions remain in force. The worker is still stopped, no OpenAI key is configured, and outstanding voice/content-review checks remain incomplete. Public accessibility does not mark those checks complete.

30 November 2026 demo amendment: the owner requested demo credentials on hosted previews and the eventual public site. ADR-0013 adds an explicit production opt-in, read-only shared staff accounts, demo-only admin audit scope and fixed original child logins. The five accounts are seeded in the synthetic database. All five HTTPS API sign-ins and isolation checks passed, along with 12 policy tests and 59 frontend tests. Disabling production demos also disables their existing sessions. See [public demo verification](metrics/public-demo-access.md). Deployment protection and the remaining public-release gates stay in place.

The owner authorized Docker-free hosting validation and the protected initial build after local Docker stopped responding. The Hobby project `bologuru-beta` is linked and protected on all deployments. After marketplace terms acceptance, Supabase Free and Upstash Free validation resources were created. Remote builds and the database-connected Preview are Ready; Supabase migrations reached `0010`, repeated content refresh and prepared queries passed, and hosted API health confirms database/Redis connectivity. Zero demo users were created; all 262 content variants remain drafts. The worker stays stopped with no OpenAI key, so overall health reports degraded as expected. Local frontend checks (57 tests, typecheck, lint), production API/worker imports, environment documentation checks and content validation pass. Full release checks and live voice remain pending. See [the hosting setup](deploy-without-local-docker.md) and [feasibility evidence](metrics/free-tier-feasibility.md). No public beta opening or paid upgrade has occurred.

Phase 7: production hardening, the full test suite and release readiness (ADR-0011). Everything that runs without a key passes locally, including the final proof from a clean clone (`docs/metrics/phase-7.md`). Phases 2–7 each have `@live` voice checks waiting on the key (blocker 4). Phase 1 is signed off and tagged `phase-1`. The repo stays **private** (owner decision 2026-11-28); everything is prepared for public release.

## What works (with demo steps)
From a clean clone, run `docker compose up --build` and open http://localhost:3000. The demo credentials are in the README; the password is `bologuru-demo`. Demo child Asha (Class 6) has all three subjects.

1. **English, SCN-ENG-01 (text, no key):** *Learn: Past-time words with the simple past*.
   - "Yesterday I go to school." gets the authored correction "For yesterday, say 'went'. Try again." and the remediation block (`present_for_past`).
   - After *Continue*, "Yesterday I went to school." is correct.
   - Three objectives: regular `-ed`, irregular verbs and time words, from Class 6 *Poorvi* Unit 2. Grading is deterministic form matching (ENG-03 tier 1): it never sees audio, so accent can't matter (LANG-05).
2. **Science, SCN-SCI-01 (text, no key):** *Learn: What evaporation is*, then *Ask a question*.
   - "Why does water evaporate?" is answered **only** from a served lesson block, followed by a real-life prediction question, then the lesson continues where it was.
   - "Why is the sky blue?" gets the authored "I don't have a reviewed lesson on that yet" reply, and a gap-log row is written.
   - Three objectives from Class 6 *Curiosity* Ch 8.
3. **Without a key:** open-ended questions show "Answer checker unavailable (OPENAI_API_KEY not set)". The answer is saved, never counted as wrong and never remediated.
4. **With a key** (not run yet): the rubric grader (ENG-03 tier 2, subject-aware) checks open answers and undecided English forms. The worker embeds served content, and doubts also match by embeddings. The voice tutor gets the new `find_reviewed_answer` tool (ADR-0008).
5. **Language (Phase 5):**
   - "Hindi mein samjhao", or the *English / हिन्दी* toggle, keeps the same block, question and state (SCN-LANG-01).
   - Marathi and Spanish requests get the authored "not yet" plus an offer of Hindi or English (SCN-LANG-02).
   - Locale never changes from what the transcriber detects (LANG-04).
   - "pehla wala" picks the first option (LANG-01).
6. **Reliability (Phase 5, against fakes):**
   - provider retries with `Retry-After` and jitter, and honest busy and quota messages
   - sideband re-attach by `call_id` within 20 s, or a graceful end with the checkpoint
   - one automatic new call after a WebRTC failure, with no duplicate grades
   - a silence prompt at 15 s and an auto-pause at 45 s
   - low-confidence transcripts asked again, never graded
   - test answers accepted only after the question was heard in full
   - push-to-talk
   - The full table is in `docs/metrics/phase-5.md`.
7. **Mic denied or insecure page:** honest messages, and text mode always remains (REL-01, E2E).
8. **Parent dashboard (Phase 6, RPT-01/02, no key):** sign in as a guardian and choose *Progress report* next to a child.
   - Completion, verified mastery, scores (with partial and "saved, not checked" counted separately), misconception frequency, consistency and revision due, per child, subject and window (Asia/Kolkata local days).
   - Every figure shows n of d, the window and its evidence records (*Table view with evidence*). A figure with nothing to divide by says "No data yet".
   - Another family's child is "Not found" (404).
9. **Parent voice assistant (Phase 6, PARENT-01, needs a key; tested against the fake sideband):**
   - A separate `parent_assistant` purpose for guardians, with only the four §6.2 tools.
   - Spoken numbers are checked against the tool output, and mismatches are flagged on the dashboard and audit-logged (RPT-03).
   - "Move Wednesday Science to 7 PM" gives a preview card (15-minute expiry). The change is saved only after a tap on *Confirm change* or the guardian's own "yes" in the provider transcript. Other-family requests, model-authored queries and unconfirmed changes are denied and audit-logged (SCN-SEC-01).
10. **Hardening (Phase 7, ADR-0011, `docs/security/threat-model.md`):**
    - Production refuses unsafe config (DEP-04): the default secret, drafts and the demo seed.
    - The child's words are purged after 30 days (SAFE-02).
    - Logout revokes the token.
    - Rate limits are per account, and request bodies are capped at 64 KB.
    - Logs are PII-free.
    - Pages carry a nonce CSP and security headers; API responses are no-store.
    - The service worker caches static assets only.
    - Every family-owned route is tested against another family (AUTH-04).
    - Images are digest-pinned and scanned; dependencies are audited (`make audit`).
    - Load test: `make load-test`.
11. Everything from Phases 1–6 still works and is still tested.

## What doesn't work yet
- **No live provider run yet** (no key):
  - the Phase 2 voice gate
  - the Phase 3 `@live` mastered/voice-viewer checks
  - the Phase 4 rubric tier, accent-by-audio test, hybrid retrieval and voice SCN-ENG-01/SCN-SCI-01
  - the Phase 5 audio suite (task success per noise condition), real re-attach by `call_id`, real 429s, and logprob-threshold calibration
  - the Phase 6 parent assistant by voice (SCN-PARENT-01/02) and the live rate of spoken-figure mismatches
  - research items H1–H4 and H10 are unverified.
- Keyless, no objective can be *mastered* (explanations aren't graded; ADR-0007). English open answers and Science predictions are saved unchecked.
- English tier 1 abstains on wrong forms that aren't authored error forms (21% of eval rows); keyless, those answers are asked again.
- Doubt retrieval misses Hinglish questions in Latin script without embeddings, and misses questions no block covers (logged as gaps).
- The child's words (answers, grader quotes, gap-log questions) are purged after 30 days (SAFE-02). That may conflict with DPDP's 1-year log minimum (lawyer question, blocker 6).
- Content is entirely AI-drafted and unreviewed.
- Phase 6 limits (ADR-0010):
  - the spoken-figure check flags after the fact and does not stop audio;
  - English number words above 99 are read only as digits;
  - schedules have history only from migration 0007 on;
  - the dashboard lists every evidence record;
  - there is no "cancel preview" button.
- Phase 7 limits (ADR-0011):
  - rate limits are per account, because no trustworthy client IP exists behind the Next proxy (login lockout per email is an accepted risk);
  - the stack doesn't terminate TLS;
  - encryption at rest, backups, monitoring and the incident runbook are deployment work (`docs/compliance.md`);
  - the e2e image isn't image-scanned (test-only);
  - there is no offline mode (the service worker caches static assets only);
  - the Hindi UI strings aren't wired in.

## Since Phase 7
- **Child accounts (ADR-0012, owner decision 2026-11-28):** each child signs in with their own username and password, set and reset by the guardian; kid mode is removed. Amends SPEC AUTH-03.

## Blockers (numbered: what's needed and from whom)
1. **Phase 2–5 sign-off (owner), after blocker 4.** Phase 1 was signed off on 2026-11-28: `phase-1` tags `abef1b6`. `main` and the tags are pushed, and CI runs on GitHub.
2. ~~English seed chapter~~: resolved 2026-11-28 (Class 6 *Poorvi* Unit 2; ADR-0008).
3. **Content review (teacher and native Hindi speaker).** All 262 variants (Maths, English, Science) are drafts, along with the eval tables. Hindi wording, terminology (हर/अंश, ल.स.) and the lexicon entries need a native review. Leave approval to a human reviewer.
4. **Live voice (owner adds `OPENAI_API_KEY` to the local, gitignored `.env`).** Needed to close Phase 2. Then I run:
   - `make audio-fixtures`
   - `make test-live`: models, rubric grader, H1 over WebSocket, H2 Hindi hints
   - `make test-e2e-live`: SCN-MATH-01 and SCN-TEST-01 by voice; H1 over WebRTC; the sideband attaches (H3); metrics

   Things to know:
   - **H1 risk:** the `gpt-transcribe` page lists `v1/realtime` as "Not supported" ("Realtime sessions over WebSocket"). If WebRTC transcripts don't arrive, voice answers return `needs_confirmation`, and I stop and ask which model to use (owner decision, 2026-11-27).
   - H4 (two sidebands on one call) needs a deliberate second attach. It is not probed, and the Redis lease stays either way.
   - H8 (Hindi voice quality) and H9 (embeddings) need a listener or a later phase.
5. **GPT-Live spike (owner decision).** See ADR-0002.
6. **DPDP questions (lawyer, before any real-child data).**
   - Retention minimum versus the 30-day transcript purge
   - Whether mastery tracking counts as "behavioural monitoring"
   - The provider's role

   See `docs/research/dpdp.md`. The consent text in `api/app/consent.py` is a placeholder for a synthetic-data build, not a legal consent.
7. **Unrelated parent CLAUDE.md (owner, optional).** `~/Desktop/projects/CLAUDE.md` (Nagarniti) loads automatically here.
8. **Push and public release (owner).**
   - Phase 6 is pushed. The Phase 7 commits are local only until you approve a push.
   - The repo stays private by your decision. To publish:
     - flip the visibility in GitHub settings;
     - enable private vulnerability reporting (for `SECURITY.md`);
     - the CI badge then renders.
9. **Real-child-data readiness (owner, lawyer, ops).** Everything marked ❌ in `docs/compliance.md`:
   - Rule 10 parent verification;
   - the notice and per-purpose consent;
   - data-processing contracts;
   - retention policy;
   - TLS, backups and the incident runbook.

## Skipped tests (and why)
All of these are **not run**, because `OPENAI_API_KEY` is not set:
- `tests/e2e/phase6.live.spec.ts`: "@live SCN-PARENT-01 by voice…" and "@live SCN-PARENT-02 by voice…"
- `api/tests/test_live_audio_suite.py::test_task_success_rate_per_condition`
- `api/tests/test_live_phase4.py`: the English rubric tier on undecided rows, and the LANG-05 three-accent tests (2 parameters)
- `tests/e2e/phase4.live.spec.ts`: "@live SCN-ENG-01 by voice" and "@live SCN-SCI-01 by voice"
- `tests/e2e/phase3.live.spec.ts`: "@live SCN-MATH-01 with the real rubric grader is mastered"
- The Phase 3 voice-viewer assertions inside "@live SCN-MATH-01 by voice"
- `api/tests/test_live_models.py::test_configured_model_exists` (4 parameters)
- `api/tests/test_live_realtime.py::test_rubric_grader_live`, `::test_h1_transcription_model_works_in_a_realtime_session` and `::test_h2_hindi_language_hints_are_accepted`
- `tests/e2e/phase2.live.spec.ts`: "@live SCN-MATH-01 by voice" and "@live SCN-TEST-01 by voice: confirm, bas karo, resume"
