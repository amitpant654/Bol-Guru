# Phase 3 metrics

Measured 2026-11-28 on the development host: macOS arm64, Docker Engine 29.5.2, Compose v5.1.3. **No `OPENAI_API_KEY` was available**, so voice and rubric-grader figures are "not measured".

## Quality (OBS-03)

| Eval set | Result | How |
|---|---|---|
| **Misconception tagger**, `evals/misconceptions/tagger.yaml` | **57/57 (100%)** after one fix, below | `api/tests/test_tagger_eval.py` runs every row through the real deterministic grader against the authored questions |
| — `added_denominators` | 16/16 | |
| — `numerators_not_scaled` | 6/6 | |
| — `multiplied_denominators` | 3/3 | |
| — `changed_denominator_only` | 4/4 | |
| — `added_same_number` | 4/4 | |
| — `bigger_numbers_bigger_fraction` | 2/2 | |
| — correct (no tag) | 14/14 | |
| — untagged wrong answer (not an authored mistake) | 4/4 | |
| — asked again (no number / several readings / unknown part word) | 3/3 | |
| — confirm a single candidate ("teen chaar" → 3/4?) | 1/1 | |
| Fraction parser table, `evals/parser/fractions.yaml` | **91/91** (2 rows added in Phase 3) | `api/tests/test_numbers.py` |

**Defect found by the eval:** the parser dropped unknown part-size words. For example, "three fifteenths" was graded as the whole number 3, a wrong grade instead of "say it again".
- **Fixed:** ordinals up to "twentieth" are now in the en-IN lexicon.
- **Fixed:** a number followed by an unknown "-th(s)" word is now ambiguous and asked again. Rows "three fifteenths" and "two thirtieths" cover it.

**Known tagger limit:**
- A wrong answer equal in value to an authored misconception but in another form ("one third" for the authored "2/6") is graded wrong but **not tagged**. It is in the table as `untagged`.
- Tagging matches the authored unreduced form only.
- The tables were written by the same author as the parser, so these are upper bounds until a native-reviewed, independent set exists (blocker 3).

## Latency

API request log (`duration_ms`) during `make test-e2e`. Small samples, local Docker:

| Route | p50 | p95 | n |
|---|---|---|---|
| `POST /api/lessons/{id}/turn` (grade + attempt + checkpoint + completion + mastery evaluation) | **51.9 ms** | 446.8 ms | 20 |
| `POST /api/lessons/{id}/step` (content-step highlight) | 56.2 ms | 79.4 ms | 2 |
| `POST /api/lessons/{id}/control` | 25.1 ms | 102.5 ms | 10 |
| `GET /api/lessons/{id}/material` (viewer manifest) | 10.2 ms | 34.8 ms | 8 |
| `GET /api/student/progress` | 43.7 ms | — | 1 |
| `GET /api/student/illustrations/{name}` | 34.5 ms | 40.9 ms | 2 |

The text-mode answer p50 went from 33.8 ms (Phase 2) to 51.9 ms, mostly from the per-answer mastery evaluation and completion union (ADR-0007).

Not measured (no key):
- voice time to first audio
- turn latency
- tool round-trip
- step-highlight lag behind the tutor's speech
- cost per session

## Mastery and completion figures (from tests, not users)

| Scenario | Completion | Mastery |
|---|---|---|
| SCN-MATH-01 keyless (E2E and pytest) | 2 of 8 blocks | Not mastered: practice 2/2, explanation **not checked**, transfer met |
| SCN-MATH-01 with a test-double rubric grader (pytest) | 2 of 8 blocks | **Mastered**, evidence: 2 practice, 1 reasoning, 1 transfer attempt ids |
| SCN-MATH-01 with the real grader (`@live`) | — | **not run: no key** |

## Build and tests
- `make check`: green, with pytest **369 passed** (7 live deselected) and Vitest **19 passed**; the full figures are in the Phase 3 report.
- `make test-e2e`: **13 passed**, 3 `@live` skipped.
- A clean clone on alternate ports reaches healthy and its E2E passes (see the Phase 3 report).
