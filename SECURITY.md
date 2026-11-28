# Security policy

BoloGuru is a pre-release, synthetic-data build: no real child data is processed (SAFE-01). We still treat every security report seriously.

## Reporting a vulnerability

- Report privately with GitHub's **"Report a vulnerability"** button (private vulnerability reporting) on this repository's *Security* tab.
- Please don't open public issues for vulnerabilities.
- Include:
  - the affected component (web, api, worker or compose);
  - steps to reproduce against a local `docker compose up` stack;
  - the impact.
- Never include real personal data in a report.

## Scope and design

- Threat model and mitigations: [docs/security/threat-model.md](docs/security/threat-model.md)
- Hardening decisions: [docs/decisions/0011-production-hardening.md](docs/decisions/0011-production-hardening.md)
- Compliance checklist (not a legal claim): [docs/compliance.md](docs/compliance.md)
- Supply-chain checks: `make audit` (pip-audit, npm audit, Trivy and gitleaks), run in CI on every push.
