# Phase 2 metrics

Measured 2026-11-27/28 on the development host: macOS arm64, Docker Engine 29.5.2, Compose v5.1.3. **No `OPENAI_API_KEY` was available**, so every voice, latency-to-audio and cost figure below is either measured against test doubles (and says so) or "not measured".

## Quality (OBS-03)

| Eval set | Result | How |
|---|---|---|
| Fraction/number parser table, `evals/parser/fractions.yaml` | **89/89 rows correct (100%)**: 72 values (en, hi Latin, Devanagari, Hinglish, digits, mixed numbers, sums), 11 ambiguous rows that must return `needs_confirmation` (with the exact candidate list), 6 with no number | `api/tests/test_numbers.py::test_parser_table` |
| Language-pack test sets (LANG-06) | **14/14** (hi-IN 10, en-IN 4) | `test_numbers.py::test_pack_test_sets` |
| Yes/no and intents (bas karo, test lo, hint, phir se) | 15/15 | `test_numbers.py::test_yes_no`, `::test_intents` |

The parser table and the parser were written by the same author (AI draft), so 100% is an upper bound. An independent, native-reviewed table is needed (blocker 3).

## Latency

| Metric | Value | How |
|---|---|---|
| Text-mode answer (`POST /api/lessons/{id}/turn`: parse, grade, attempt insert, checkpoint, render) | p50 **33.8 ms**, p95 248.7 ms, n=11 | API request log (`duration_ms`) during `make test-e2e`; small sample |
| Text-mode control (`POST /api/lessons/{id}/control`) | p50 **10.1 ms**, p95 17.9 ms, n=7 | as above |
| Start a lesson (`POST /api/lessons`, plan build + first render) | p50 **24.9 ms**, p95 52.8 ms, n=4 | as above |
| Time to first audio (OBS-01) | **not measured: no key** | Measured in the browser from the data channel (`output_audio_buffer.started`) and stored by `POST /api/lessons/{id}/metrics` |
| Turn latency, end of speech to first audio (OBS-01) | **not measured: no key** | as above (`speech_stopped` → `output_audio_buffer.started`) |
| Tool round-trip on the sideband (OBS-01) | **not measured live: no key**. Against the test-only fake server it is recorded per call (`tool_rtt_ms`) and asserted present. | `api/tests/test_sideband.py` |
| Reconnect count (OBS-01) | not measured: sideband reconnect is REL-06 (Phase 5) | |

## Cost (OBS-02)

| Metric | Value | How |
|---|---|---|
| Cost per voice session | **not measured: no key** | The worker accumulates `response.done.usage` and transcription `usage.seconds`, prices them from `config/pricing.yaml`, and stores `metrics.cost_usd` |
| Cost formula check | Synthetic usage (1,000 audio-in, 200 text-in, 500 audio-out and 50 text-out tokens, 2 s transcription) → **$0.06615** | `test_sideband.py::test_tool_dispatch_grades_the_transcript_and_records_usage` against the prices in `config/pricing.yaml` (re-verified 2026-11-27) |

## Build and tests

| Metric | Value |
|---|---|
| Clean clone (`git clone` → `docker compose up --build --wait`, no `.env`, alternate ports) | all 5 long-running services healthy; `/api/health` phase 2, voice "OPENAI_API_KEY is not set on the server"; Playwright 11 passed, 2 `@live` skipped against that stack |
| `make check` | no-fakes clean, gitleaks no leaks, content-check 0 errors, ruff and mypy clean (66 files), pytest **261 passed** (7 live deselected) in about 34 s, ESLint and `tsc` clean, Vitest **12 passed** |
| `make test-e2e` | **11 passed**, 2 skipped (`@live`, no key) |
| `make test-live` | **7 skipped**: "OPENAI_API_KEY is not set; live provider test not run" |
