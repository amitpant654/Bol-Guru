# Phase 1 metrics

Measured on 2026-11-27 on the development host: macOS arm64, Docker Engine 29.5.2, Compose v5.1.3, a VM with 8 CPUs and about 4 GB of RAM.

| Metric | Value | How |
|---|---|---|
| `docker compose down -v && up --build --wait` until all services are healthy | **26 s** (cached image layers) | Wall clock. `migrate` runs Alembic 0001→0003, then seeds content and demo data. |
| Re-running the seed on a populated DB (`docker compose run --rm migrate`) | **4 s**, identical counts | Container start included. The counts are 3 objectives, 52 items, 98 variants, 4 packs, 3 demo users and 2 demo children. |
| Seed idempotency | identical row counts **and** per-table content checksums after a second run | `tests/test_migrations_seed.py::test_seed_is_idempotent_and_keeps_reviews` |
| `GET /api/auth/me` through the web proxy | p50 **6.6 ms**, p95 15.9 ms (n=30) | `curl time_total`, signed in as the demo guardian |
| `GET /api/students` | p50 **5.7 ms**, p95 8.8 ms (n=30) | as above |
| `GET /api/review/items?limit=500` (98 rows) | p50 **8.2 ms**, p95 51.0 ms (n=20) | signed in as the demo reviewer |
| `POST /api/auth/login` (argon2id verify) | p50 **67 ms** (n=5) | Deliberately slow hashing |
| Test durations | API pytest **92 passed** in about 18–22 s; worker 1 in 0.2 s; Vitest 3 in about 4 s; Playwright **8 passed** in 11.2 s | `make check`, `make test-e2e` |

## Content (CONTENT-06, Maths only)
| | Count |
|---|---|
| Chapters (verified NCERT metadata) | 1: Class 6 *Ganita Prakash* Ch 7 "Fractions" |
| Objectives | 3: equivalent fractions, then adding like fractions, then adding unlike fractions (a prerequisite DAG) |
| Content items | 52 (o1: 17, o2: 17, o3: 18) |
| Locale variants | 98 (49 en-IN and 49 hi-IN; revision configs have no locale) |
| Variants reviewed by a teacher | **0**. All 98 are `draft` after a clean seed. Every hi-IN variant has `needs_native_review: true`. |
| Misconception tags | 6 distinct (`added_denominators`, `numerators_not_scaled`, `multiplied_denominators`, `changed_denominator_only`, `added_same_number`, `bigger_numbers_bigger_fraction`) across 7 misconception items |
| hi-IN number-word lexicon (LANG-06) | 11 entries, plus a 10-utterance test set (data only, with no parser yet) |

## Not measured
- **Voice latency and cost:** not measured, because there are no provider calls in Phase 1.
- **Quality (OBS-03 eval sets):** not measured. The parser, graders and retrieval arrive in Phases 2–4. The hi-IN lexicon `test_set` is ready to become the parser eval table.
- **Content pedagogical quality:** not measured. It needs human teacher review and native Hindi review (Blocker 3).
- **Accessibility:** not measured with an automated audit (axe or Lighthouse). Contrast pairs were chosen for AA, and touch targets are at least 44 px. The screenshots were checked by eye at 1280 px and 390 px.
