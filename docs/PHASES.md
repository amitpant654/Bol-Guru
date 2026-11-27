# Phase status

Claude Code updates this file at the end of every phase. A phase is "done" only after its exit gate passes and the audit prompt finds nothing blocking.

| Phase | Status | Git tag | Report |
|---|---|---|---|
| 0 Verify and scaffold | exit gate passed locally (2026-11-27) | `phase-0` | Phase 0 report (in session) |
| 1 Auth, curriculum and bilingual material | **done**: owner signed off 2026-11-28 | `phase-1` | Phase 1 report (in session) |
| 2 Live Maths voice and grading | **partial**: keyless exit-gate items pass locally (2026-11-28); live voice not run (no key yet) | | Phase 2 report (in session) |
| 3 Remediation and material viewer | **keyless exit gate passed locally (2026-11-28)**; the `@live` mastered/voice checks wait on the key | | Phase 3 report (in session) |
| 4 English and Science | not started | | |
| 5 Bilingual robustness and recovery | not started | | |
| 6 Parent dashboard and voice assistant | not started | | |
| 7 Security, testing and deployment | not started | | |

## Current phase
Phase 3: remediation, mastery, spaced revision and the material viewer. Everything that runs without a key passes locally. The `@live` checks (mastered with the real rubric grader, step highlights driven by the voice tutor) wait on the key, like Phase 2's live gate (blocker 4).

Phase 2 itself is still **partial**: its live voice check also waits on the key. Phase 1 was signed off and tagged `phase-1` on 2026-11-28.

## What works (with demo steps)
From a clean clone, run `docker compose up --build` and open http://localhost:3000. The demo credentials are in the README; the password is `bologuru-demo`.

1. **SCN-MATH-01, complete (text mode, no key):**
   - Steps: guardian, then an `en-IN` child, then *Start session*, then *Learn: Adding fractions with different denominators*, *Start the lesson* and *Continue*.
   - "two sixths": tagged `added_denominators`, with the authored misconception remediation and the worked example.
   - The **viewer** shows the worked example with its static SVG illustration (alt text, draft badge). *Next step* moves the highlighted step and its caption.
   - *Continue*, then "three fourths": the recheck. It never counts toward mastery (ADR-0007).
   - "How did you get that?": the answer is stored, ungraded without a key.
   - Two **new** practice items (5/6, 7/8): each counts if answered with no hints.
   - The transfer problem (11/12), then a summary with completion and mastery shown separately.
2. **My progress (CUR-05):**
   - "Covered 2 of 8 lesson blocks"
   - "Not mastered yet: practice 2/2 ✓, explanation not checked (no grader), new problem solved without hints ✓"
   - Revision status
3. **Mastery (ENG-04):** recorded only after the practice threshold, a rubric-checked explanation and a transfer answer with no hints. The evidence (attempt ids, thresholds, rule version) is stored. Proven with a test-double grader in pytest; live: not run.
4. **Gap routing:**
   - Answering "2/4" to the first question (`numerators_not_scaled`) checkpoints the lesson and offers *Practise the earlier skill first* (Equivalent fractions).
   - *Continue where I stopped* re-asks the same question.
5. **Hints (UX-02):** progressive levels 1..n on practice items, recorded per attempt (`hints_used`). A hinted answer is not independent.
6. **Spaced revision (ENG-07):**
   - The worker schedules review 0 when an objective is mastered.
   - Due items show on the student home page as *Revise: …*.
   - A revision session moves the schedule: all correct goes to the next interval; any wrong goes back to the first.
7. **Viewer events (ENG-08 client):** the client drops unknown, duplicate, stale and unknown-block events. Voice uses the same `ContentStep` event through the `set_authored_content_step` tool.
8. **UX-04:** an offline banner, plus the listening/hearing/thinking/speaking/paused states from Phase 2.
9. Everything from Phases 1 and 2 still works and is still tested, including the text-mode chapter test with confirm, "bas karo" and resume.

## What doesn't work yet
- **No live provider run yet** (no key). Phase 2's voice gate and Phase 3's `@live` checks have not run. H1–H4 and H10 are unverified.
- Keyless, no objective can reach *mastered*, because explanations aren't graded (owner decision; ADR-0007).
- Only o3 has an authored gap mapping. The 3 illustrations and the mapping are AI drafts awaiting teacher review.
- A wrong answer equal in value to an authored misconception but in another form ("one third" for "2/6") is graded wrong but not tagged (see `docs/metrics/phase-3.md`).
- Mastery is never revoked, and a failed revision only resets the schedule.
- Not in this phase: transcript purge (SAFE-02), sideband/WebRTC recovery (REL-02..07, Phase 5), English and Science (Phase 4), parent dashboard (Phase 6), offline mode / service worker, token revocation (ADR-0005).

## Blockers (numbered: what's needed and from whom)
1. **Phase 2 and Phase 3 sign-off (owner), after blocker 4.** Phase 1 was signed off on 2026-11-28: `phase-1` tags `abef1b6`. `main` and the tags are pushed, and CI runs on GitHub.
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
- `tests/e2e/phase3.live.spec.ts`: "@live SCN-MATH-01 with the real rubric grader is mastered"
- The Phase 3 voice-viewer assertions inside "@live SCN-MATH-01 by voice"
- `api/tests/test_live_models.py::test_configured_model_exists` (4 parameters)
- `api/tests/test_live_realtime.py::test_rubric_grader_live`, `::test_h1_transcription_model_works_in_a_realtime_session` and `::test_h2_hindi_language_hints_are_accepted`
- `tests/e2e/phase2.live.spec.ts`: "@live SCN-MATH-01 by voice" and "@live SCN-TEST-01 by voice: confirm, bas karo, resume"
