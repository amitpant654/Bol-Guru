# content/

Authored curriculum content (CONTENT-01). It is validated by JSON Schema, linted, and loaded by the idempotent seed on every `docker compose up`. Design: [ADR-0004](../docs/decisions/0004-curriculum-content-model.md).

| Path | Contents |
|---|---|
| `schema/*.schema.json` | JSON Schema 2020-12: curriculum, chapter, objective, language pack |
| `curriculum.yaml` | Grades 4–10 and subjects |
| `language-packs/<bcp47>/pack.yaml` | `en-IN` and `hi-IN` are `supported`; `mr-IN` and `es` are `planned` and empty (LANG-03) |
| `maths/class-6/ganita-prakash/ch07-fractions/` | `chapter.yaml` (verified NCERT metadata only), plus one YAML file per objective in `objectives/` |

## Rules (enforced by `make content-check`)
- **CUR-06.** Every objective has, in **every supported locale**:
  - diagnostic questions
  - prerequisites, or `entry_point.reason`
  - at least 2 ordered explanation steps
  - at least 1 worked example
  - misconceptions, each mapped from at least one question answer
  - practice items, each with at least 3 hint levels
  - a rubric with a reasoning criterion
  - at least 1 transfer problem
  - a revision config
- **No NCERT text or images.** Chapter files hold verified metadata only (CUR-02). Everything else is `rights: original_authored`, with `provenance`.
- **Files never carry review decisions.** Reviewers approve or reject each locale variant in the reviewer UI (`/review`). Editing an approved text sends it back to `draft`.
- **Drafts** are labelled "Draft – not yet teacher-reviewed" wherever they're shown. Every `hi-IN` variant sets `needs_native_review: true` (CONTENT-02).

## Current content
There are 3 objectives (equivalent fractions, adding like fractions, adding unlike fractions), with 52 items and 98 locale variants. All of it was drafted by Claude and **none of it has been teacher-reviewed**.
