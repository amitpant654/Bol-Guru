# Phase 7 metrics: hardening, full test run and final proof

Measured 2026-11-28 on the development host: macOS arm64, Docker Engine 29.5.2, Compose v5.1.3. **No `OPENAI_API_KEY` was available**, so every `@live` test was skipped and is listed as **not run**.

## Full test run (commit `b70793e`)

| Command | Result |
|---|---|
| `make check` | Green. no-fakes scan; gitleaks (working tree): no leaks; content-check: 4 packs, 3 chapters, 9 objectives, 140 items, 262 locale variants, 0 errors; ruff and mypy: 104 files clean; **pytest: 573 passed**, 12 deselected (live); ESLint and tsc clean; **Vitest: 25 passed** |
| `make test-e2e` (chromium, fault and secure projects) | **25 passed**, 7 skipped (`@live`) |
| `make test-live` | 12 skipped: "OPENAI_API_KEY is not set; live provider test not run" |
| `make test-e2e-live` | 7 skipped (not run): SCN-MATH-01 by voice, SCN-MATH-01 mastered with the real grader, SCN-TEST-01 by voice, SCN-ENG-01 by voice, SCN-SCI-01 by voice, SCN-PARENT-01 by voice, SCN-PARENT-02 by voice |
| `make audit` | Green. pip-audit: "No known vulnerabilities found"; npm audit for web and e2e: "found 0 vulnerabilities"; Trivy (api, web, db, redis): no fixable HIGH or CRITICAL issues; gitleaks over all 69 commits: no leaks |

**Suites inside those runs**
- unit and integration: the 573 API tests
- fault: `test_faults.py`, `test_retry.py`, `test_robustness.py`, and the E2E `@fault` project
- audio: `test_mix_audio.py` (keyless). The live audio suite is **not run**.
- evals: listed below
- security: `test_hardening.py`, `test_cross_family.py`, `test_parent_security.py`, E2E `security.spec.ts`
- accessibility: axe WCAG 2.1 A/AA on 7 pages, 0 violations

## Eval sets (OBS-03, final numbers)

| Set | Result | Source |
|---|---|---|
| Fraction and number parser (`evals/parser/fractions.yaml`) | 91/91 | `test_numbers.py` |
| Misconception tagger (`evals/misconceptions/tagger.yaml`) | 78/78 | `test_tagger_eval.py` |
| English grader, deterministic tier (`evals/english/grader.yaml`) | correct-class P/R 1.00/1.00; incorrect precision 1.00, recall 0.68; 79% decided keyless. Rubric tier **not run** (no key) | `test_english_eval.py` |
| Science retrieval (`evals/retrieval/science.yaml`) | in-scope hit rate 81% (13/16); out-of-scope false matches 0% (0/10). Hybrid (embeddings) **not run** | `test_retrieval_eval.py` |
| **Hinglish code-switch (`evals/hinglish/code_switch.yaml`, new)** | **47/48 (98%)**: number 15/15, intent 9/9, language 6/6, option 5/5, confirm 7/7, yes/no 5/6 | `test_hinglish_eval.py` |

- The one miss: "that's not correct" contains both a yes word and a no word, so the parser returns "ask again" instead of "no". That is safe, but not ideal.
- All rows were written by the same author (Claude) as the code. Treat these as upper bounds until a teacher and a native speaker add independent rows (blocker 3).

## Load test (`make load-test`, `scripts/load_test.py`)

- 50 synthetic families went through the web proxy (`http://web:3000`), the same path a browser uses. Setup took 8.4 s.
- Then 50 concurrent users ran for 60 s: 25 guardians (report, child list and health) and 25 children (lesson state, continue and answer turns), each with a 0.2–0.6 s think time.

| Endpoint | Requests | RPS | p50 ms | p95 ms | p99 ms | 5xx / transport errors | 429 |
|---|---|---|---|---|---|---|---|
| `GET /api/health` | 2557 | 42.6 | 49 | 137 | 258 | 0 | 0 |
| `GET /api/students` | 2557 | 42.6 | 41 | 135 | 219 | 0 | 0 |
| `GET /api/students/{id}/report` | 2557 | 42.6 | 69 | 207 | 309 | 0 | 0 |
| `GET /api/lessons/{id}` | 2610 | 43.5 | 38 | 139 | 260 | 0 | 537 |
| `POST /api/lessons/{id}/control` | 2610 | 43.5 | 44 | 158 | 281 | 0 | 535 |
| `POST /api/lessons/{id}/turn` | 2610 | 43.5 | 50 | 188 | 291 | 0 | 559 |

- **Total:** 15,501 requests, 258 RPS, **0 errors**.
- **The 429s are the per-student lesson limit working** (240 per minute, ADR-0011). Each scripted child sends about 300 lesson requests a minute, far more than a real child, who sends a few. No guardian request was ever limited.
- **Report service alone** (phase-6 metrics): 21.7 ms median on a 1,020-attempt history.

## Final proof: a clean clone with no `.env`

Steps, run exactly:
1. `make down` (stops the dev stack and deletes its volumes).
2. Remove every `bologuru-*` image.
3. `git clone file://…/Bol-Guru <scratch>/proof` at `b70793e`. The local clone is used because Phase 7 isn't pushed yet; pushing waits for approval.
4. Inside the clone:
   - `docker compose build --no-cache --pull`
   - `docker compose up --detach --wait`
   - run the README demo path in Chromium (scripted, with screenshots)
   - the full keyless E2E suite.

The build cache of other projects on this machine was deliberately left alone: `--no-cache --pull` rebuilds every BoloGuru layer, but the pinned base images were already present locally.

| Step | Time | Result |
|---|---|---|
| `docker compose build --no-cache --pull` | 34 s | exit 0 |
| `docker compose up --detach --wait` | 20 s | db, redis, api, worker and web healthy. `/api/health` reports phase 7, and voice unavailable "OPENAI_API_KEY is not set on the server". Pages carry the nonce CSP |
| Status page | 0.3 s | "Status: Phase 7" |
| Guardian signup and consent | 0.5 s | lands on `/parent` |
| Add a synthetic child (Class 6, en-IN) | 0.3 s | profile page |
| Kid mode: text lesson SCN-MATH-01 (`two sixths` → remediation → `three fourths` → explanation → practice → transfer `11/12`) | 2.8 s | "Covered … lesson blocks"; mastery honestly "not mastered" (the explanation can't be checked without a key) |
| Progress page | 0.3 s | "Not mastered yet…" |
| Return to parent, sign in, progress report | 0.5 s | 4 of 5 checked answers correct, "Misconception: Added the denominators too" 1 of 5, completion 2 of 22, consistency "No data yet". The voice panel says "Voice unavailable: OPENAI_API_KEY is not set on the server" |
| Reviewer sign-in | n/a | `/review` loads. The scripted step spent 30 s waiting on an optional sign-out link that didn't match; that time is not an app delay |
| Full keyless E2E against the clone | 25 s | 25 passed, 7 `@live` skipped |

**With a key (voice): not run, no key.** The owner should run, from a clean clone:
1. Put `OPENAI_API_KEY=…` in `.env`.
2. `docker compose up --build`.
3. `make audio-fixtures`.
4. `make test-live`.
5. `make test-e2e-live` (7 voice scenarios, including SCN-PARENT-01/02).
6. Then, by hand at http://localhost:3000: *Talk instead (voice)* in a lesson, and *Start voice assistant* on a progress report. Ask "Move Wednesday Science to 7 PM" and say "yes".

## Supply-chain scan record (first run → fixed)

| Image | First scan | After fixes (ADR-0011) |
|---|---|---|
| api (also worker and migrate) | 1 Debian HIGH (libzstd1); 5 Python HIGH, in the unused system pip's vendored urllib3 and msgpack, and in the uv build cache | 0 |
| web | 6 HIGH in the bundled npm's undici and brace-expansion | 0 (npm removed from the runtime image) |
| db (pgvector 0.8.7-pg18) | 59 HIGH and 1 CRITICAL: Debian krb5, zlib and zstd, plus the Go stdlib inside `gosu` | 0 (`db/Dockerfile`: Debian fixes, runs as postgres, no gosu) |
| redis 8.10.3-alpine3.23 | 0 | 0 |
| e2e (test-only, not deployed) | 9 HIGH in Playwright's bundled npm | not image-scanned; `npm audit`: 0 |

## Not measured

- Live voice latency (time to first audio, turn latency), cost per session, and the live rate of spoken-figure mismatches: **not measured, no key**.
- Image sizes: not recorded.
