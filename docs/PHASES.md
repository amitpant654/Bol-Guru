# Phase status

Claude Code updates this file at the end of every phase. A phase is "done" only after its exit gate passes and the audit prompt finds nothing blocking.

| Phase | Status | Git tag | Report |
|---|---|---|---|
| 0 Verify and scaffold | exit gate passed locally (2026-11-27) | `phase-0` | Phase 0 report (in session) |
| 1 Auth, curriculum and bilingual material | exit gate passed locally (2026-11-27); committed, awaiting audit and sign-off | | Phase 1 report (in session) |
| 2 Live Maths voice and grading | not started | | |
| 3 Remediation and material viewer | not started | | |
| 4 English and Science | not started | | |
| 5 Bilingual robustness and recovery | not started | | |
| 6 Parent dashboard and voice assistant | not started | | |
| 7 Security, testing and deployment | not started | | |

## Current phase
Phase 1, auth, curriculum and bilingual material. The exit gate passed locally on 2026-11-27. It is committed locally on `main` but not pushed, and `phase-1` is not tagged until the owner signs off (blocker 1).

## What works (with demo steps)
From a clean clone, run `docker compose up --build` and open http://localhost:3000. The demo credentials are in the README; the password is `bologuru-demo`.

1. **Guardian** (`guardian@demo.bologuru.test`, or sign up at `/signup`):
   - Accept consent (AUTH-06).
   - Add or edit synthetic children: class, subjects, language (en-IN or hi-IN only), goals.
   - Set a weekly schedule in Asia/Kolkata, with overlap and subject checks.
   - Delete a child: a hard delete plus an audit record (SAFE-03).
2. **Kid mode** (AUTH-03):
   - Choose *Start session as Asha* to switch the browser to a student session.
   - It shows a read-only preview of the Class 6 Fractions material in English or Hindi. Every draft carries the "Draft – not yet teacher-reviewed" badge (CONTENT-03).
   - Parent pages and APIs are blocked (403, then a redirect). *Return to parent* signs out.
3. **Reviewer** (`reviewer@demo.bologuru.test`):
   - `/review` filters by status, locale and kind.
   - Each item shows en-IN and hi-IN side by side, with the rights and provenance, the answer-key structure and the history.
   - Approve or reject with a note. Every decision is audit-logged and can be revised.
4. **Admin** (`admin@demo.bologuru.test`): `/admin` shows the audit log (ids only, no names). `POST /api/admin/users` creates reviewers.
5. **Content pipeline:**
   - `content/` YAML is validated by JSON Schema and linted for CUR-06 in both locales (`make content-check`).
   - It is loaded by the idempotent seed on every `up`. Review decisions survive a reseed unless the text changes.
6. **Policy layer:**
   - Every `/api` route declares its roles, and a meta-test checks each route against all 5 caller types.
   - Another family's child returns 404 on every student route.
   - Real (non-synthetic) child profiles are refused (SAFE-01), backed by a DB constraint.

## What doesn't work yet
- No voice, tutoring engine, grading, completion or mastery writes. The tables exist and stay empty (Phase 2 onwards).
- Only Maths content, and only one chapter with 3 objectives. English and Science are Phase 4.
- **No content is teacher-reviewed.** Everything is an AI draft, and the Hindi needs a native reviewer.
- The UI is English-only. The Hindi UI strings are in the language pack but not wired in.
- The LANG-06 lexicon is data only. Its parser arrives with grading (Phase 2).
- There's no service worker, so the app has no offline mode.
- Logout doesn't revoke a copied token before it expires (ADR-0005; Phase 7 hardening).

## Blockers (numbered: what's needed and from whom)
1. **Push, CI and the `phase-1` tag (owner).**
   - Both phases are committed locally. `phase-0` tags a faithful rebuild of the Phase 0 tree: the originals were never committed, and the rebuild was re-verified with `make check` and `make test-e2e` before tagging.
   - Pushing `main` and the tags needs your approval. CI has never run on GitHub.
   - `phase-1` is tagged after your sign-off.
2. **English seed chapter (owner, before Phase 4).** Class 4 *Santoor* Ch 9, or Class 6 *Poorvi* Unit 2? See `docs/research/ncert.md`.
3. **Content review (teacher and native Hindi speaker).** All 98 Maths variants are drafts. Hindi wording, terminology (हर/अंश, ल.स.) and the lexicon entries need a native review. Leave approval to a human reviewer.
4. **Live provider checks (owner provides an `OPENAI_API_KEY` in Phase 2).** Research items H1–H9 in `docs/research/openai-realtime.md`.
5. **GPT-Live spike (owner decision).** See ADR-0002.
6. **DPDP questions (lawyer, before any real-child data).**
   - Retention minimum versus the 30-day transcript purge
   - Whether mastery tracking counts as "behavioural monitoring"
   - The provider's role

   See `docs/research/dpdp.md`. The consent text in `api/app/consent.py` is a placeholder for a synthetic-data build, not a legal consent.
7. **Unrelated parent CLAUDE.md (owner, optional).** `~/Desktop/projects/CLAUDE.md` (Nagarniti) loads automatically here.

## Skipped tests (and why)
- `api/tests/test_live_models.py::test_configured_model_exists`, all 4 parameters: **not run**, because `OPENAI_API_KEY` is not set.
