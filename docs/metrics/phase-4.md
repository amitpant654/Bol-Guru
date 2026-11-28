# Phase 4 metrics

Measured 2026-11-28 on the development host: macOS arm64, Docker Engine 29.5.2, Compose v5.1.3. **No `OPENAI_API_KEY` was available**, so the rubric tier, embeddings, accent-neutrality-by-audio and voice figures are "not measured".

## Quality (OBS-03)

### English grader, `evals/english/grader.yaml` (62 utterances, deterministic tier)
`truth` is a teacher's judgement under the item's authored rubric criterion. The deterministic tier may abstain ("undecided"). With a key, abstentions go to the rubric grader; keyless, the child is asked to say it again.

| Class | Precision | Recall | TP / FP / truth |
|---|---|---|---|
| correct | **1.00** | **1.00** | 21 / 0 / 21 |
| incorrect (needs correction) | **1.00** | **0.68** | 28 / 0 / 41 |

- Misconception tag accuracy on caught errors: **1.00**. All 4 English tags are covered: `present_for_past`, `overregularized_ed`, `double_past` and `ed_spelling`.
- Coverage (rows decided by tier 1): **79%**. The 13 undecided rows are exactly the wrong forms that have no authored error mapping, for example "gone", "was walking", "cries", "has written".
- Rubric tier on those 13 rows: **not measured: no key** (`tests/test_live_phase4.py::test_english_rubric_tier_on_undecided_rows`).

### Accent neutrality (LANG-05)
- Grading reads text only, by construction. `tests/test_english.py::test_lang05_grade_depends_on_words_not_delivery` shows that 5 deliveries of the same sentence get the same grade: filler words, case and punctuation (the text side of how speech varies).
- The same sentence in 3 TTS accents (Indian, Tamil-accented and Bengali-accented English) going through Realtime transcription to the grader: **not measured: no key** (`test_lang05_same_sentence_three_accents_same_grade`).

### Doubt retrieval, `evals/retrieval/science.yaml` (16 in scope, 10 out of scope; FTS, keyless)

| Metric | Value |
|---|---|
| In-scope hit rate (the expected objective's block) | **81% (13/16)** |
| In-scope answered from the wrong objective | **0** |
| Out-of-scope false matches (answered when it should say "no reviewed lesson") | **0% (0/10)** |

- **Misses:**
  - 2 Hinglish questions in Latin script ("pani bhaap kyun banta hai?"): no Latin-script Hindi content exists, so FTS can't match them. Embeddings may; see below.
  - "Why does a fan make me feel cool after a bath?": no teaching *block* covers baths, so this is a real content gap, and the gap log records it.
- **Calibration:** `COVERAGE_MIN = 0.6`. On equal coverage, the order of preference is the current lesson's objective, then explanation steps, then earlier objectives.
- **Hybrid (FTS + embeddings):** **not measured: no key**. The embedding job and the query path are tested against a test double (`tests/test_embeddings.py`).

### Misconception tagger, `evals/misconceptions/tagger.yaml`
- **78/78**: the 57 Maths rows from Phase 3, plus 21 Science multiple-choice rows covering all 9 Science tags.

## Latency
API request log (`duration_ms`) during `make test-e2e`. The API had just restarted, so samples are small:

| Route | p50 | p95 | n |
|---|---|---|---|
| `POST /api/lessons/{id}/turn` (English form grading) | 47.6 ms | 65.6 ms | 3 |
| `POST /api/lessons/{id}/doubt` (FTS retrieval + gap log or block) | 49.7 ms | 51.6 ms | 2 |
| `GET /api/lessons/{id}/material` | 10.2 ms | 13.3 ms | 2 |

Not measured (no key):
- rubric-grader latency
- question-embedding latency
- voice time to first audio and turn latency

## Cost
- Embedding cost: computed per run from `config/pricing.yaml`, `text-embedding-3-small` input $0.02 per 1M tokens, and logged by the worker. **Not measured: no key.**
- Rubric-grader and voice cost: **not measured: no key.**

## Content (CONTENT-06)

| | Maths | English | Science |
|---|---|---|---|
| Verified chapter | Class 6 *Ganita Prakash* Ch 7 | Class 6 *Poorvi* Unit 2 "The Unlikely Best Friends" | Class 6 *Curiosity* Ch 8 |
| Objectives | 3 | 3 | 3 |
| Items / locale variants (whole seed) | | | 140 items, 262 variants |
| Teacher-reviewed | 0 | 0 | 0 |

All content is AI-drafted, and every hi-IN variant is flagged `needs_native_review`.
