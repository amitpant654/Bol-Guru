# ADR-0008: English and Science: form grading, rubric tiers, retrieval for doubts, a new tool

- Status: accepted (Phase 4). Owner decisions, 2026-11-28.
- Spec: CONTENT-06, ENG-03, LANG-05, SCN-ENG-01, SCN-SCI-01, SPEC §6.1 (addition)

## Decisions

### 1. Chapters
- **English:** Class 6 *Poorvi*, Unit 2, "The Unlikely Best Friends". NCERT has no grammar chapter for the simple past; this text's "Let us learn" item is the anchor.
- **Science:** Class 6 *Curiosity*, Ch 8, "A Journey through States of Water".
- **Shared grade:** every seed subject is now Class 6.
- **Status:** all lessons are AI drafts and stay `draft` until a teacher reviews them. The Hindi variants need a native reviewer.

### 2. English grading tiers (ENG-03)
- **Tier 1, deterministic:** the new `form` answer type. It looks for the target verb form and the authored error forms in the child's words.
  - Target form found, no error form → correct.
  - An error form found → incorrect, with the misconception tag.
  - Neither found → undecided.
- **Tier 2, the rubric grader:** handles undecided `form` answers, `text` answers and reasoning. Its instructions depend on the subject: English judges meaning and grammar; Maths and Science judge the idea. None of them judges pronunciation, accent or transcription spelling (LANG-05).
- **Tier 3, low confidence:** confidence below 0.7 → `needs_confirmation`.
- **Text only:** grading only ever sees text (typed, or the provider transcript), never audio.

### 3. Without a key
- **Rubric-only items** are still asked, with a visible "answer checker unavailable" badge, and stored `ungraded` with the reason.
- **The engine treats `ungraded` as neutral:**
  - no remediation
  - a practice item moves on without counting
  - a transfer item goes to the summary
- **Mastery** stays "not checked" (ADR-0007).

### 4. Retrieval for doubts
- **What is searched:** only *served* teaching blocks (explanation steps, worked examples, misconception remediations under `CONTENT_SERVE_MODE`) in the child's grade, subjects and locale.
- **FTS, always:** a generated `tsvector`, with `english` for en-IN and `simple` for hi-IN. A match needs a calibrated share of the question's lexemes.
- **pgvector:** used when a key exists and the block has an embedding (text-embedding-3-small, 1536).
- **No match:** the authored "no reviewed lesson yet" reply, and a `doubt_gaps` row holding the question text (owner decision). The row is cascade-deleted with the child, and is not purged until SAFE-02 exists.
- **Science follow-up:** after a matched Science doubt, the engine asks that objective's real-life prediction (transfer) question, then returns to where the child was.

### 5. New student tool `find_reviewed_answer(question)`
- Added to the `student_lesson` allow-list (an addition to SPEC §6.1, approved 2026-11-28) so that SCN-SCI-01 works by voice.
- It runs the same retrieval service on the provider's transcript, and returns authored text or the authored no-match line.

## Consequences
- Doubt quality depends on authored content coverage. Every gap is logged for authors.
- FTS thresholds are constants calibrated on `evals/retrieval/science.yaml`. They need recalibrating as content grows.
- English grades in keyless mode are only as good as the authored form and error lists; anything else is undecided until the grader runs.
