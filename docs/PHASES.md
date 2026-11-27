# Phase status

Claude Code updates this file at the end of every phase. A phase is "done" only after its exit gate passes and the audit prompt finds nothing blocking.

| Phase | Status | Git tag | Report |
|---|---|---|---|
| 0 Verify and scaffold | exit gate passed locally; awaiting audit and push | | Phase 0 report (in the session; summary below) |
| 1 Auth, curriculum and bilingual material | not started | | |
| 2 Live Maths voice and grading | not started | | |
| 3 Remediation and material viewer | not started | | |
| 4 English and Science | not started | | |
| 5 Bilingual robustness and recovery | not started | | |
| 6 Parent dashboard and voice assistant | not started | | |
| 7 Security, testing and deployment | not started | | |

## Current phase
Phase 0, verify and scaffold. The exit gate passed locally on 2026-11-27. Nothing is committed or pushed, and CI on GitHub has not run yet (blocker 1).

## What works (with demo steps)
1. Run `git clone … && cd Bol-Guru && docker compose up --build`.
2. All six services come up: `db`, `redis`, `api`, `worker` and `web` report healthy, and `migrate` exits 0.
3. Open http://localhost:3000. The status page shows:
   - Database OK, Redis OK and Worker OK, each from a real check
   - **"Voice unavailable: OPENAI_API_KEY is not set on the server"**
4. `GET /api/health`, directly or through the web proxy, returns the same data as JSON.
5. Tests:
   - `make check` is green: no-fakes, gitleaks, content-check, ruff, mypy, ESLint, tsc, 9 pytest tests and 3 Vitest tests.
   - `make test-e2e` passes 4 Playwright tests.
6. Research is in `docs/research/` (openai-realtime, ncert, dpdp, docker), with URLs and access dates. The ADRs are in `docs/decisions/` (0001–0003). Prices are in `config/pricing.yaml`.

## What doesn't work yet
- Every product feature (auth, curriculum, lessons, voice, grading, dashboards) belongs to Phases 1–7.
- The PWA has no service worker, so there's no offline mode. The manifest and icons only make it installable.
- The seed is an intentional no-op until Phase 1.
- The CI workflow hasn't run on GitHub.

## Blockers (numbered: what's needed and from whom)
1. **Git identity, commit, push and CI (owner).** This machine has no `user.name` or `user.email` configured, so nothing is committed yet; all files are staged. Set an identity, approve the commits and a push to `main`, and GitHub Actions will run `.github/workflows/ci.yml` for the first time. The clean-clone contract was proven by building the exact staged file set in an empty directory.
2. **English seed chapter (owner).** NCERT has no grammar chapter for simple past tense. The candidates are:
   - Class 4 *Santoor* Ch 9 (an exercise on the simple past, medium confidence)
   - Class 6 *Poorvi* Unit 2 (past-tense forms)

   Maths (Class 6 *Ganita Prakash* Ch 7) and Science (Class 6 *Curiosity* Ch 8) are both Class 6, so Poorvi would keep all three seeds in one grade. See `docs/research/ncert.md`.
3. **Live provider checks (owner provides an `OPENAI_API_KEY` in Phase 2).** None of these can be checked from the docs. Research IDs H1–H9 are in `docs/research/openai-realtime.md`.
   - Whether `gpt-transcribe` works for input transcription in a WebRTC realtime session (H1)
   - Whether `hi` and `en` are accepted as transcription languages, and which script comes back (H2)
   - Whether the sideband can re-attach by `call_id`, and what happens near the 60-minute limit (H3, H7)
4. **Hindi voice quality (native Hindi speaker).** `marin` and `cedar` need a listening test (H8). GPT-Live offers a Hindi voice, `nira`; see ADR-0002.
5. **GPT-Live spike (owner decision).** Realtime stays the default under VOICE-09. Do you want a time-boxed spike before Phase 2? See ADR-0002.
6. **DPDP questions (lawyer, before any real-child data, which stays blocked under SAFE-01).** Details are in `docs/research/dpdp.md`.
   - **Retention:** the Rules have a one-year minimum (Rule 8(3) and Rule 6(1)(e)). How does that fit with `TRANSCRIPT_RETENTION_DAYS=30` and the guardian hard delete (SAFE-02/03)?
   - **Behavioural monitoring:** does mastery tracking count as behavioural monitoring under s.9(3)?
   - **Status:** is BoloGuru an "educational institution", or a school's data processor?
   - **The provider:** is OpenAI a processor or a fiduciary?

   The children's obligations start around 13–14 May 2027; the exact day is unverified.
7. **Unrelated parent CLAUDE.md (owner, optional).** `~/Desktop/projects/CLAUDE.md` belongs to a different project (Nagarniti) and loads automatically in this repo's sessions. Moving the repo out of `~/Desktop/projects` would avoid conflicting instructions.

## Skipped tests (and why)
- `api/tests/test_live_models.py::test_configured_model_exists`, all 4 parameters: **not run**. `OPENAI_API_KEY` is not set, and the test skips with that reason.
