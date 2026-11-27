# ADR-0003: No Docker Compose template, so use a standard layout

- Status: accepted
- Date: 2026-11-27
- Decided by: project owner (confirmed in the Phase 0 planning session)

## Context
CLAUDE.md §3 says the repo was created from a Docker Compose template and that its compose file name, location and layout must be kept. When Phase 0 started, the GitHub repo had no commits. Locally it held only `CLAUDE.md`, `SPEC.md` and `PHASES.md` at the root. There was no compose file and no template structure to keep. CLAUDE.md and the Phase 0 prompt refer to `docs/SPEC.md` and `docs/PHASES.md`.

## Options
1. Stop until a template is provided.
2. Treat the repo as having no template and use the Compose defaults plus the monorepo layout named in the Phase 0 prompt.

## Decision
Option 2, confirmed by the owner. Specifically:
- `compose.yaml` sits at the repo root, the default file name Compose looks for.
- Top-level directories: `web/`, `api/`, `worker/`, `content/`, `evals/`, `docs/`, `tests/e2e/`, `config/` and `scripts/`.
- `SPEC.md` and `PHASES.md` moved into `docs/`, which matches CLAUDE.md.

## Consequences
- If a template turns up later, reconcile it in a new ADR.
- Docker is the only host requirement. Every `make` target runs tools in containers.
