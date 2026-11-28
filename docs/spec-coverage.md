# Spec coverage matrix (end of Phase 7, 2026-11-28)

Every ID in `docs/SPEC.md`, with its status, main code and tests.

**Status**
- ✅ Implemented and tested without a key.
- ⚠️ Implemented, but part of it is only proven by `@live` tests that have **not run** (no `OPENAI_API_KEY`, blocker 4), or it is partial as noted.
- ❌ Not implemented.

**Test locations**
- `test_*.py` files are in `api/tests/`.
- `*.spec.ts` files are in `tests/e2e/`.
- `*.test.ts(x)` files are in `web/tests/`.

## Users, roles and auth

| ID | Status | Code | Tests |
|---|---|---|---|
| AUTH-01 | ✅ | `api/app/authz.py` `require` | `test_route_roles.py` (every route × every role) |
| AUTH-02 | ✅ | `api/app/security.py`, `routers/auth.py` (argon2id, httpOnly JWT, CSRF; revocation added in Phase 7) | `test_auth.py`, `test_security.py`, `test_hardening.py::test_logout_revokes_a_copied_cookie` |
| AUTH-03 | ✅ (amended by ADR-0012: children sign in themselves; kid mode removed) | `routers/auth.py` `child_login`, `routers/students.py` `set_login` | `test_child_login.py`, `phase1.spec.ts` |
| AUTH-04 | ✅ | `authz.py` (`students_query`, `load_student`, `load_lesson_session`, `load_parent_session`) | `test_cross_family.py` (every family-owned route, 404 like a missing row) and per-feature tests |
| AUTH-05 | ✅ | `app/schedule.py`, `routers/students.py` | `test_students.py`, `test_schedule_preview.py`, `phase1.spec.ts` |
| AUTH-06 | ✅ (placeholder consent text) | `app/consent.py`, `routers/consent.py` | `test_auth.py::test_consent_flow`, `test_students.py` |
| AUTH-07 | ✅ | `app/seed.py`, `app/config.py` `unsafe_config` | `test_migrations_seed.py`, `test_hardening.py`, `phase1.spec.ts` |

## Languages and language packs

| ID | Status | Code | Tests |
|---|---|---|---|
| LANG-01 | ✅ (keyless parts); Indian-accent audio ⚠️ live | `grading/numbers.py`, language packs | `test_language.py`, `test_numbers.py`, `test_hinglish_eval.py` (47/48) |
| LANG-02 | ✅ | `content/language-packs/*/pack.yaml`, schema | `test_content.py`, `make content-check` |
| LANG-03 | ✅ | `tutor/service.py` `switch_locale` | `test_language.py`, `phase5.spec.ts` |
| LANG-04 | ✅ | `voice/sideband.py` (detected language ignored) | `test_language.py::test_lang_04…` |
| LANG-05 | ⚠️ | `grading/grade.py` (text only, never audio) | `test_english.py::test_lang05…`. The three-accent audio check is `@live` (`test_live_phase4.py`): **not run** |
| LANG-06 | ✅ | `grading/numbers.py` | `test_numbers.py` (91/91 eval) |

## Curriculum model

| ID | Status | Code | Tests |
|---|---|---|---|
| CUR-01 | ✅ | `models.py`, migrations 0003 | `test_curriculum_obs.py` |
| CUR-02 | ✅ (metadata verified in Phase 1) | content schemas | `test_content.py` |
| CUR-03 | ✅ | migration 0003, `content/loader.py` | `test_migrations_seed.py`, `test_content.py` |
| CUR-04 | ✅ | `content/lint.py` | `test_content.py` |
| CUR-05 | ✅ | `tutor/mastery.py`, `report.py` (completion separate from mastery) | `test_lessons.py`, `test_report.py`, `viewer.test.tsx` |
| CUR-06 | ✅ | `content/lint.py` | `test_content.py::test_linter_enforces_cur06` |

## Content authoring and review

| ID | Status | Code | Tests |
|---|---|---|---|
| CONTENT-01..05 | ✅ | `content/`, `content/loader.py`, `content/serve.py`, `routers/review.py` | `test_content.py`, `test_review.py`, `phase1.spec.ts` |
| CONTENT-06 | ✅ (all variants are AI drafts awaiting review, blocker 3) | `content/` (Maths, English, Science; en and hi) | `test_content.py`, `make content-check` |

## Student experience

| ID | Status | Code | Tests |
|---|---|---|---|
| UX-01 | ✅ | `web/components/lesson-message.tsx`, `material-viewer.tsx` | `viewer.test.tsx`, `phase3.spec.ts` |
| UX-02 | ✅ text and fake sideband; live barge-in ⚠️ | `routers/lessons.py`, `voice/sideband.py` | `phase2.spec.ts`, `test_robustness.py` |
| UX-03 | ✅ | text mode; push-to-talk in `voice/realtime.py` | `test_robustness.py`, phases 2–6 E2E |
| UX-04 | ✅ | `web/app/globals.css` | `security.spec.ts` (axe WCAG 2.1 A/AA on 7 pages), `voice.test.ts` |
| UX-05 | ✅ | `web/lib/lesson.ts` | `lesson.test.ts` |

## Voice

| ID | Status | Code | Tests |
|---|---|---|---|
| VOICE-01 | ⚠️ | `web/lib/voice.ts` | `voice.test.ts` (secure-context refusal). The real WebRTC path is `@live`: **not run** |
| VOICE-02/03 | ✅ against a provider test double | `routers/voice.py` | `test_voice_session.py` |
| VOICE-04 | ⚠️ | `web/lib/voice.ts` | `@live` only: **not run** |
| VOICE-05 | ✅ fake sideband; live attach ⚠️ (research H3) | `voice/sideband.py` | `test_sideband.py`, `test_faults.py` |
| VOICE-06 | ✅ | `tutor/tools.py`, `parent_tools.py` | `test_sideband.py`, `test_parent_security.py` |
| VOICE-07 | ✅ | SSE `routers/lessons.py` `sse`, `routers/parent.py` | `test_lessons.py`, `test_parent_voice.py` |
| VOICE-08 | ✅ fake; live transcription ⚠️ (research H1) | `voice/sideband.py` | `test_sideband.py` |
| VOICE-09 | ✅ config; model-exists check ⚠️ live | `config.py`, `health.py` | `test_voice_status.py`; `test_live_models.py` **not run** |

## Tutoring engine

| ID | Status | Code | Tests |
|---|---|---|---|
| ENG-01..03 | ✅; rubric tier ⚠️ live | `tutor/engine.py`, `grading/*` | `test_engine.py`, `test_rubric.py`, `test_english.py`; `test_live_realtime.py::test_rubric_grader_live` **not run** |
| ENG-04 | ✅ rule; "mastered" needs the rubric grader (key) | `tutor/mastery.py` | `test_mastery.py`; `phase3.live.spec.ts` **not run** |
| ENG-05..08 | ✅ | `tutor/service.py`, `tutor/revision.py`, `web/lib/lesson.ts` | `test_lessons.py`, `test_engine.py`, `test_revision.py`, `test_worker.py`, `lesson.test.ts` |

## Acceptance scenarios

| ID | Status | Tests |
|---|---|---|
| SCN-MATH-01 | ✅ text / ⚠️ voice | `phase2.spec.ts`, `phase3.spec.ts`, `test_lessons.py`; `phase2.live.spec.ts`, `phase3.live.spec.ts` **not run** |
| SCN-ENG-01 | ✅ text / ⚠️ voice | `phase4.spec.ts`, `test_english.py`; `phase4.live.spec.ts` **not run** |
| SCN-SCI-01 | ✅ text / ⚠️ voice | `phase4.spec.ts`, `test_science.py`; `phase4.live.spec.ts` **not run** |
| SCN-LANG-01/02 | ✅ | `phase5.spec.ts`, `test_language.py` |
| SCN-TEST-01 | ✅ text / ⚠️ voice | `phase2.spec.ts`, `test_lessons.py`; `phase2.live.spec.ts` **not run** |
| SCN-PARENT-01 | ✅ fake sideband / ⚠️ voice | `test_parent_voice.py`, `phase6.spec.ts`; `phase6.live.spec.ts` **not run** |
| SCN-PARENT-02 | ✅ fake sideband / ⚠️ voice | `test_parent_voice.py`, `test_schedule_preview.py`; `phase6.live.spec.ts` **not run** |
| SCN-SEC-01 | ✅ | `test_parent_security.py`, `test_cross_family.py` |

## Parent dashboard and reports

| ID | Status | Code | Tests |
|---|---|---|---|
| RPT-01/02 | ✅ | `app/report.py`, `routers/parent.py`, `web/components/report-view.tsx` | `test_report.py`, `report.test.tsx`, `phase6.spec.ts` |
| RPT-03 | ✅ fake; live mismatch rate ⚠️ | `voice/sideband.py` `ParentCallRunner._on_spoken` | `test_parent_voice.py` |
| PARENT-01 | ✅ | `routers/voice.py`, `parent_tools.py` | `test_voice_session.py`, `test_parent_security.py` |

## Reliability and recovery

| ID | Status | Code | Tests |
|---|---|---|---|
| REL-01 | ✅ | `web/lib/voice.ts` | `voice.test.ts`, `phase5.spec.ts` (`@fault`) |
| REL-02 | ✅ fake; audio-suite success rate ⚠️ live | `voice/sideband.py`, `scripts/mix_audio.py` | `test_robustness.py`, `test_mix_audio.py`; `test_live_audio_suite.py` **not run** |
| REL-03..05 | ✅ | `voice/sideband.py`, `providers.py` | `test_robustness.py`, `test_retry.py` |
| REL-06/07 | ✅ fake; the browser's automatic re-call is not driven by a test | `voice/sideband.py`, lesson page | `test_faults.py` |

## Safety, privacy and compliance

| ID | Status | Code | Tests |
|---|---|---|---|
| SAFE-01 | ✅ synthetic-only block, plus `docs/compliance.md` (a checklist, not a legal claim) | `routers/students.py`, DB CHECK | `test_students.py` |
| SAFE-02 | ✅ | `app/retention.py`, `app/worker.py`, `config.py` (raw audio refused) | `test_hardening.py::test_retention_*`, `::test_production_refuses_unsafe_settings` |
| SAFE-03 | ✅ | `routers/students.py` (CASCADE, Redis, live-call stop) | `test_students.py::test_delete_is_hard_across_all_tables_and_cache` |
| SAFE-04 | ✅ | `ratelimit.py`, `main.py` `BodyLimit`, `logs.py`, tool allow-lists, session caps | `test_hardening.py`, `test_voice_session.py`, `test_sideband.py`, `test_parent_security.py` |
| SAFE-05 | ✅ | `routers/lessons.py` deflection, `voice/realtime.py`, `parent_tools.py` instructions | `test_lessons.py`, `test_parent_security.py` |

## Observability, quality, latency and cost

| ID | Status | Code | Tests |
|---|---|---|---|
| OBS-01 | ✅ capture; ⚠️ no live numbers | `voice/sideband.py`, `routers/lessons.py` and `routers/voice.py` metrics | `test_sideband.py`, `voice.test.ts` |
| OBS-02 | ✅ | `voice/cost.py`, `config/pricing.yaml` | `test_sideband.py` (cost computed from the yaml) |
| OBS-03 | ✅ (5 eval sets) | `evals/` | `test_numbers.py`, `test_tagger_eval.py`, `test_english_eval.py`, `test_retrieval_eval.py`, `test_hinglish_eval.py` |
| OBS-04 | ⚠️ | `scripts/make_audio_fixtures.py`, manifest | `test_curriculum_obs.py`. The speech clips need the key: only `silence.wav` exists |

## Deployment

| ID | Status | Code | Tests |
|---|---|---|---|
| DEP-01 | ✅ | `compose.yaml` (db built from `db/Dockerfile`) | CI `e2e`, the final proof (`docs/metrics/phase-7.md`) |
| DEP-02 | ✅ | `compose.yaml` defaults | CI `e2e` (no `.env`), the final proof |
| DEP-03 | ✅ | `routers/voice.py`, `health.py` | `test_voice_session.py`, `status.spec.ts` |
| DEP-04 | ✅ | `config.py` `unsafe_config`, `refuse_unsafe` | `test_hardening.py` (subprocess starts of the API, worker and seed) |
| DEP-05 | ✅ | `.github/workflows/ci.yml` (check, e2e, audit) | CI runs |
| DEP-06 | ✅ | `README.md` | `test_env_docs.py` (the env table matches the code) |
