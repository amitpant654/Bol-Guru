# ADR-0004: Curriculum and content data model

- Status: accepted (Phase 1)
- Date: 2026-11-27
- Spec: CUR-01 to CUR-06, CONTENT-01 to CONTENT-03, LANG-02, LANG-03, LANG-06

## Context
CUR-01 requires every curriculum level (Grade → Subject → Textbook → Chapter → Topic → Objective → Lesson → Practice → Assessment) to be a table with a stable id and a `version`. It also requires per-block locale variants that share block ids. CUR-04 requires `rights`, `provenance` and a per-locale `review_status` on every content item. The engine (Phase 2) needs locale-independent answer keys and misconception mappings next to locale-specific prompts.

## Decision
1. **Hierarchy tables.** `grades`, `subjects`, `textbooks`, `chapters`, `topics`, `objectives`, `lessons`, `practice_sets` and `assessments` each have a stable string id and a `version`.
   - `textbooks` and `chapters` carry only verified NCERT metadata: `source_url`, `verification_status`, `verified_at` and `verified_by` (CUR-02).
   - Each objective owns exactly one lesson, practice set and assessment, with ids derived as `<objective>.lesson`, `.practice` and `.assessment`.
2. **Content items.** All authored material is in one `content_items` table, with a `kind`:
   - In lessons: `explanation_step`, `worked_example`, `misconception`
   - In practice sets: `diagnostic_question`, `practice_question`, `transfer_question`
   - In assessments: `assessment_question`
   - On the objective itself: `rubric`, `revision_config`

   `structure` (JSONB) holds the locale-independent data the engine grades against: answer keys, MCQ options, misconception answer→tag mappings, rubric criteria and weights, and revision intervals. Every item has `rights` and `provenance`, which it inherits from its objective file.
3. **Locale variants.** `content_variants (item_id, locale)` holds:
   - `body`: what is shown or spoken
   - `body_hash`
   - `review_status`, `reviewed_by`, `reviewed_at`, `review_note`
   - `needs_native_review`

   One item id is shared by all of its locale variants, which lets language switching keep the block (SCN-LANG-01).
4. **Hints** sit inside each practice item's locale body as an ordered list of at least 3 levels, so they are reviewed with their question. They are not separate items.
5. **Labels.** Topic and objective titles are short per-locale labels (JSONB) stored on the hierarchy rows. They are not separate reviewable items. The content they label is reviewed.
6. **Prerequisite DAG (CUR-03).** It is checked twice:
   - the loader runs a DFS before the seed writes anything
   - a Postgres trigger runs a recursive-CTE check that rejects any edge that would close a cycle
7. **Files are the source.** Content is authored in `content/` as YAML, validated by JSON Schema 2020-12 (`content/schema/`). The linter (`python -m app.content.lint`, run by `make content-check`) adds the CUR-06 completeness rules for every objective and every supported locale.
   - Files cannot carry review decisions; the schema forbids it.
   - Review decisions live only in the database and change only through the reviewer UI.
8. **Seed upsert rule.** The seed runs on every `docker compose up`.
   - If a variant's `body_hash` is unchanged, its review decision is kept.
   - If the authored body changes, the variant goes back to `draft`.
   - Items removed from a file are deleted.
   - If the content fails the linter, the seed refuses to run.
9. **Completion and mastery are separate tables** (CUR-05): `objective_completion` and `objective_mastery`. Neither is derived from the other.
10. **Language packs.** Packs are files validated by schema and also stored in `language_packs` (with `status` and the full `data`).
    - Planned packs (`mr-IN`, `es`) must be empty apart from their limitation message.
    - The LANG-06 number-word lexicon is data only. Ambiguous standalone forms such as "paune" are marked `needs_confirmation`.

## Consequences
- One table and one review workflow cover every kind of content. Adding a kind means changing the schema, the linter and the `kind` CHECK constraint.
- JSONB `structure` keeps answer keys flexible. The engine must validate it with Pydantic when reading.
- Editing a published text automatically sends it back for review. That's intended, because an approval applies to specific text.
