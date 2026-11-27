# evals/

Quality evaluation sets per SPEC OBS-03.

| Set | File | Run by | Since |
|---|---|---|---|
| Fraction/number parser (en, hi, Hinglish, Devanagari, ambiguous) | `parser/fractions.yaml` | `api/tests/test_numbers.py` (every row is a test case) | Phase 2 |
| Hinglish code-switch utterances | — | — | later (Phase 5) |
| English grammar grader | — | — | later (Phase 4) |
| Science retrieval | — | — | later (Phase 4) |

The parser table was authored by the same author as the parser (AI draft), so its accuracy is an
upper bound until a native reviewer adds independent rows (blocker 3 in `docs/PHASES.md`).
