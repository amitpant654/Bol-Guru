# ADR-0007: Mastery rule, recheck semantics, gap routing and spaced revision

- Status: accepted (Phase 3). Owner decisions, 2026-11-28.
- Spec: ENG-04, ENG-07, CUR-05, SCN-MATH-01, CONTENT-05, UX-01/05

## Context
Phase 3 asked for "RECHECK with a new item", while SCN-MATH-01 has the child answer "Three-fourths" to the same 1/2 + 1/4 question right after the worked example, which shows exactly that sum. ENG-04 mastery needs a rubric-checked explanation, but without a key (Phase 2 decision) explanations are stored ungraded. The diagnostic stage must route to prerequisite gaps, and the content had no mapping from answers to prerequisites.

## Decisions

### 1. Recheck
After remediation the **same question** is asked once. That is the SCN-MATH-01 wording, and it is never independent evidence (`attempts.independent = false`). The engine then asks "Kaise nikala?" once per lesson.

After that, **new practice items** (the real recheck) follow until the objective's `min_correct_practice` independent correct answers exist (counted across sessions), and then the transfer problem.

A practice answer is independent only if it used no hints and is not a recheck. A wrong practice answer is remediated and rechecked on the same item (not counted), then the next new item follows.

### 2. Mastery (`app/tutor/mastery.py`)
A pure rule over persisted attempts. All three must hold, with thresholds taken from `objectives.mastery`:
- `min_correct_practice` distinct practice questions answered correctly and independently
- a reasoning answer that the **rubric grader** (`grader = rubric_model`) judged correct, when required
- a correct transfer answer with no hints, when required

Without a grader the reasoning criterion is `not_checked`, never assumed. So a keyless lesson is honestly "Not mastered yet: … explanation not checked (no grader)". Mastery is written once, with its evidence (attempt ids, thresholds, rule version), and Phase 3 never revokes it.

### 3. Gap routing
An optional authored `gap: <objective>` sits on a **diagnostic** misconception mapping. The linter enforces that it is a transitive prerequisite.
- **When it routes:** only on the first answer to a diagnostic (never on a recheck), and only if that prerequisite isn't mastered.
- **What happens:** the lesson ends with a checkpoint at the same question and a "Practise the earlier skill first" card. The prerequisite lesson carries `return_to`, its end offers "Back to the lesson I was doing", and resuming re-asks the same question.
- **First mapping:** o3 `numerators_not_scaled` routes to o1 (equivalent fractions). `added_denominators` stays in-lesson (SCN-MATH-01). The mapping is a Claude draft pending teacher review.

### 4. Completion (CUR-05)
Completion counts the distinct authored blocks shown (explanation steps, worked examples, misconception remediations), as a union across the student's sessions of that lesson, out of the objective's blocks.

It is stored in `objective_completion` and is never derived from mastery, or the other way round.

### 5. Spaced revision (ENG-07)
Intervals come from the authored `revision_config` (e.g. 1, 3, 7, 21 days).
- **Scheduling:** the worker job (60 s, Redis lock `job:revision`) schedules review 0 at mastered_at + the first interval.
- **Revision session:** reviews `items_per_review` practice items, rotating by step. All correct moves to the next interval; any wrong goes back to the first interval; after the last interval the schedule is done (`due_at` NULL).
- **Surfacing:** due items show on the student home page.

### 6. Viewer and step highlights
`ContentStep(block_id, step_index)` is an engine event, valid only for the current block and step range.
- **Voice:** the `set_authored_content_step` tool sends it.
- **Text mode:** "Next step" (`POST /api/lessons/{id}/step`) sends the same event, so both modes behave identically.
- **Highlights:** per step, never per word. Captions are the authored step text, plus "Tutor said:" from the provider's output transcript in voice mode.
- **Client checks:** besides unknown type, duplicate and stale events, the client also drops events for blocks missing from the session's material manifest.

## Consequences
- The keyless E2E stops at an honest "Not mastered yet". The "→ mastered" path is proven by a pytest with a test-double grader, plus `@live` tests.
- Gap routing depends on authored data; objectives without `gap` mappings remediate in place.
- Mastery is evaluated after every graded answer. That adds about 20 ms per answer (text-mode p50 went from 34 to 52 ms).
