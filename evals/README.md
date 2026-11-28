# evals/

Quality evaluation sets per SPEC OBS-03. Each set is run by a pytest file that prints the figures recorded in `docs/metrics/phase-N.md`.

| Set | File | Run by | Since |
|---|---|---|---|
| Fraction/number parser (en, hi, Hinglish, Devanagari, ambiguous) | `parser/fractions.yaml` | `api/tests/test_numbers.py` | Phase 2 |
| Misconception tagger (Maths, Science) | `misconceptions/tagger.yaml` | `api/tests/test_tagger_eval.py` | Phase 3 |
| English grader (precision/recall; deterministic tier keyless, rubric tier `@live`) | `english/grader.yaml` | `api/tests/test_english_eval.py`, `test_live_phase4.py` | Phase 4 |
| Science doubt retrieval (hit / false-match rate) | `retrieval/science.yaml` | `api/tests/test_retrieval_eval.py` | Phase 4 |
| Hinglish code-switch utterances (numbers, intents, language requests, option picks, yes/no, strict confirmation) | `hinglish/code_switch.yaml` | `api/tests/test_hinglish_eval.py` | Phase 7 |

The same author (Claude, AI draft) wrote these tables and the code they test, so the figures are upper bounds until a teacher and a native Hindi speaker add independent rows (blocker 3).
