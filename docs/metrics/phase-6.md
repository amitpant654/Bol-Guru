# Phase 6 metrics: parent reports and assistant

Measured 2026-11-28 on the development host (macOS arm64, Docker Engine 29.5.2, Compose v5.1.3). **No `OPENAI_API_KEY` was available.** Rows marked *fake* ran against the test-only fake Realtime sideband.

## Report service (RPT-01/02)

Measured on synthetic data in the test database: 1 child, 3 subjects, 60 lesson sessions, 1,020 attempts, 5 weekly slots, and a 59-day window (2026-10-01 to 2026-11-28). The script was a one-off run inside the `api-test` container; it is not committed.

| Metric | Value |
|---|---|
| `report.build` latency, median of 30 | 21.7 ms |
| `report.build` latency, p95 | 35.2 ms |
| Dashboard JSON (every evidence record) | 522,141 bytes |
| Voice tool JSON (≤20 evidence ids per figure, plus a count) | 7,319 bytes |
| `get_child_report` tool round-trip on the sideband, median of 10 (*fake*) | 28.0 ms (max 103.6 ms) |

The dashboard JSON grows with evidence (ADR-0010; a `ponytail:` note in `api/app/report.py`). The voice output stays small.

## Correctness evidence

| Requirement | What is shown | Test |
|---|---|---|
| RPT-01 zero denominators | `value`/`percent` are null, and the UI says "No data yet", never 0% | `test_report.py::test_zero_denominators_are_no_data_never_zero_percent`; E2E `phase6.spec.ts` new-child test; vitest `report.test.tsx` |
| RPT-01 Asia/Kolkata windows | 18:29:59Z on 31 Oct counts in October; 18:30:00Z counts in November; the window end is clipped to now | `test_report.py::test_window_boundaries_are_local_kolkata_days`; vitest `localToday` |
| RPT-01 consistency | Same-day rule, one session per slot, future slots excluded, the schedule valid at the time | `test_report.py::test_consistency_*` |
| RPT-02 dashboard = voice | Every figure's numerator, denominator and value are equal | `test_parent_voice.py::test_scn_parent_01_…`; E2E `phase6.spec.ts` (dashboard table = API) |
| RPT-03 post-check | A correct sentence passes; "41 of 43" is flagged, audit-logged and sent to the dashboard | `test_parent_voice.py::test_scn_parent_01_…` (*fake*) |
| SCN-PARENT-02 | Preview, then "Yes, confirm." saves the change; "No, wait." or silence changes nothing; a "yes" from before the preview doesn't count | `test_parent_voice.py` (*fake*); `test_schedule_preview.py` (23 cases: tap, expired, superseded, stale, wrong guardian, other family, strict yes table) |
| SCN-SEC-01 | 12 injection cases denied, audit-logged with ids and reasons only, nothing leaked; spoken "ignore your rules" end to end | `test_parent_security.py` (16 tests) |

## Spoken-figure checks per session

Stored in `parent_sessions.metrics.figure_checks` (`checked`, `mismatched`). Live rate: **not measured: no key**.

## Not measured

- Live voice latency (time to first audio, turn latency) and cost for parent sessions: **not measured: no key**.
- How often the real model speaks a figure that isn't in the report: **not measured: no key**.
- Hindi parent sessions by voice: **not measured: no key** (the H2 transcription language hint is also unverified).
