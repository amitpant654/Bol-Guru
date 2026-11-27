# Phase status

Claude Code updates this file at the end of every phase. A phase is "done" only after its exit gate passes and the audit prompt finds nothing blocking.

| Phase | Status | Git tag | Report |
|---|---|---|---|
| 0 Verify and scaffold | exit gate passed locally (2026-11-27) | `phase-0` | Phase 0 report (in session) |
| 1 Auth, curriculum and bilingual material | exit gate passed locally (2026-11-27); committed, awaiting audit and sign-off | | Phase 1 report (in session) |
| 2 Live Maths voice and grading | **partial**: keyless exit-gate items pass locally (2026-11-28); live voice not run (no key yet) | | Phase 2 report (in session) |
| 3 Remediation and material viewer | not started | | |
| 4 English and Science | not started | | |
| 5 Bilingual robustness and recovery | not started | | |
| 6 Parent dashboard and voice assistant | not started | | |
| 7 Security, testing and deployment | not started | | |

## Current phase
Phase 2, live Maths voice and grading. Everything that runs without a provider key passes: clean-clone compose, text-mode lesson and chapter test, contract tests against a fake sideband, and `make check`. **The live half of the exit gate (a real voice lesson) has not run, because no `OPENAI_API_KEY` was available.** Phase 2 stays partial until the owner adds the key and the `@live` tests pass (blocker 4). Phase 1 is committed but still awaits sign-off (blocker 1).

## What works (with demo steps)
From a clean clone, run `docker compose up --build` and open http://localhost:3000. The demo credentials are in the README; the password is `bologuru-demo`.

1. **Text-mode lesson (UX-03, SCN-MATH-01, no key):**
   - Steps: guardian, then a child (an `en-IN` child shows English), then *Start session*, then *Learn: Adding fractions with different denominators*, *Start the lesson* and *Continue*.
   - "two sixths": the answer is tagged `added_denominators`, and the misconception block plus the worked example are shown.
   - *Continue*, then "three fourths": correct. The tutor asks "How did you get that?" and the explanation is stored **ungraded** with the reason (no key).
   - The transfer problem follows ("11/12"), then a verified summary.
2. **Chapter test (SCN-TEST-01, no key):**
   - *Chapter test* asks 5 questions, one at a time.
   - "nau gyarah" asks "Did you mean 9/11?", and *Yes* grades it.
   - "bas karo" writes a checkpoint and ends the lesson. Reloading offers *Continue where I stopped (test question 4)*.
3. **Controls (UX-02):** large Pause/Resume, Repeat, Hint (practice only, never in a test), Chapter test and Stop buttons. Typed "bas karo", "test lo", "hint" and "phir se" work too.
4. **Voice (VOICE-01..09):**
   - Without a key, the page shows "Voice unavailable: OPENAI_API_KEY is not set on the server" and the voice button is disabled (DEP-03).
   - With a key, the browser opens WebRTC: mic, then the `oai-events` channel, then an offer to `/api/voice/session`.
   - The API relays the offer to `/v1/realtime/calls`, keeps the `call_id` and queues the attach.
   - The worker attaches the sideband (Redis lease), runs the tools through the same engine and grades the provider transcript.
   - UI events reach the page over SSE (ENG-08 envelope). The visible states are listening, hearing, thinking, speaking and paused.
   - The browser reports time to first audio and turn latency, and the worker stores usage and cost.
   - All of this is covered by contract tests and **not yet run live**.
5. **Grading and persistence:**
   - The deterministic en/hi/Hinglish parser (LANG-06) never guesses on ambiguous input.
   - Attempts are idempotent on `(session_id, attempt_key)`.
   - Checkpoints are optimistic on `state_version`.
   - A rubric grader (Responses API, JSON schema) runs when the key is set.
6. Everything from Phase 1 (guardian, kid mode, reviewer, admin, content pipeline, policy layer) still works and is still tested.

## What doesn't work yet
- **Live voice has not been run.** H1, H2, H3, H4 and H10 are unverified (see blocker 4).
- No mastery decisions (ENG-04; Phase 3). `get_student_progress` reads the completion and mastery tables, which stay empty. Remediation is one misconception block plus a worked example, then authored steps after 2 failed rechecks (depth is Phase 3).
- Without a key, reasoning answers are stored ungraded (owner decision, 2026-11-27).
- No transcript purge job yet (SAFE-02): `attempts.answer_text` keeps the child's words. All data is synthetic.
- Sideband reconnect, WebRTC recovery and silence handling (REL-02..07) are Phase 5. If the sideband drops, the call is not re-attached.
- Only Maths, with one chapter. **No content is teacher-reviewed.** The UI is English-only. There is no service worker and no offline mode. Logout doesn't revoke a copied token (ADR-0005).

## Blockers (numbered: what's needed and from whom)
1. **Push, CI and the `phase-1` tag (owner).**
   - Both phases are committed locally. `phase-0` tags a faithful rebuild of the Phase 0 tree: the originals were never committed, and the rebuild was re-verified with `make check` and `make test-e2e` before tagging.
   - Pushing `main` and the tags needs your approval. CI has never run on GitHub.
   - `phase-1` is tagged after your sign-off.
2. **English seed chapter (owner, before Phase 4).** Class 4 *Santoor* Ch 9, or Class 6 *Poorvi* Unit 2? See `docs/research/ncert.md`.
3. **Content review (teacher and native Hindi speaker).** All 98 Maths variants are drafts. Hindi wording, terminology (हर/अंश, ल.स.) and the lexicon entries need a native review. Leave approval to a human reviewer.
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

## Skipped tests (and why)
All of these are **not run**, because `OPENAI_API_KEY` is not set:
- `api/tests/test_live_models.py::test_configured_model_exists` (4 parameters)
- `api/tests/test_live_realtime.py::test_rubric_grader_live`, `::test_h1_transcription_model_works_in_a_realtime_session` and `::test_h2_hindi_language_hints_are_accepted`
- `tests/e2e/phase2.live.spec.ts`: "@live SCN-MATH-01 by voice" and "@live SCN-TEST-01 by voice: confirm, bas karo, resume"
