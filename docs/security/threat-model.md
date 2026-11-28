# Threat model (Phase 7)

**Scope:**
- The BoloGuru stack as shipped: web (Next.js), API (FastAPI), worker, Postgres and Redis (Docker Compose), and the OpenAI Realtime provider.
- Data is synthetic only (SAFE-01).
- Hardening decisions: ADR-0011. Verified platform facts: `docs/research/security.md`.

## Assets

| Asset | Where | Why it matters |
|---|---|---|
| Child profile (synthetic name, grade, subjects, schedule) | Postgres `students`, `schedule_slots` | Personal data of a child once real (DPDP) |
| The child's words (typed answers, transcripts, unanswered questions, grader quotes) | `attempts.answer_text`, `attempts.evidence`, `doubt_gaps` | The most sensitive data. Purged after 30 days (SAFE-02) |
| Live voice audio | Browser ↔ provider only (WebRTC) | Never stored by us (`STORE_RAW_AUDIO=true` is refused) |
| Grades, mastery and reports | `attempts`, `objective_mastery`, `block_views`, report service | Must be accurate. The backend is the only writer |
| Guardian credentials and sessions | `users.password_hash` (argon2id), JWT cookie | Account takeover means access to a child's data |
| `OPENAI_API_KEY`, `SECRET_KEY` | Server env only | Cost abuse, token forgery |
| Audit log | `audit_log` (ids and reasons only) | Accountability. Must hold no PII |

## Actors

- **Guardian:** trusted for their own family only.
- **Child:** signs in with their own username and password (set by the guardian, ADR-0012); a student token scoped to their own lessons.
- **Another family:** authenticated, malicious or curious.
- **Reviewer and admin:** staff with no family, who can't see child data.
- **Anonymous network attacker.**
- **Malicious model output or prompt injection:** the realtime model is treated as untrusted. It only calls typed tools.
- **The provider itself:** a processor (DPDP Q5).
- **A supply-chain attacker:** compromised dependencies or images.

## Trust boundaries

```mermaid
flowchart LR
  B[Browser] -- "HTTPS (TLS in deployment), cookies, /api/* same-origin" --> W[web: Next.js proxy + CSP]
  W -- "compose network" --> A[API]
  A -- SQL bound params --> P[(Postgres)]
  A -- pub/sub, limits, revocation --> R[(Redis)]
  K[worker] -- sideband WSS, server key --> O[OpenAI Realtime]
  B -- "WebRTC media + data channel (peer-to-peer)" --> O
  A -- "POST /v1/realtime/calls (server key)" --> O
  K --> P
  K --> R
```

1. **Browser ↔ web/API:** everything the browser sends is untrusted. Authentication, CSRF, roles and family scope are enforced in the API (`app/authz.py`), never in the UI.
2. **API ↔ worker (Redis):** both are internal and trusted. Redis isn't published to the host.
3. **Worker ↔ provider sideband:**
   - Provider events are untrusted input: tool arguments are validated, and the grade uses the provider's input transcript, never the model's arguments (VOICE-08).
   - The model can't write state except through typed, authorized tools (VOICE-06, PARENT-01).
4. **Browser ↔ provider media:**
   - Audio goes straight to the provider.
   - The browser never holds the API key.
   - Tools never run in the browser.

## STRIDE: threats → mitigations → code → tests

| # | Threat | Mitigation | Code | Test |
|---|---|---|---|---|
| S-1 | Forged session token | HS256 JWT signed with `SECRET_KEY`. Production refuses the default secret or one under 32 characters (DEP-04) | `app/security.py`, `app/config.py` `unsafe_config` | `test_security.py`, `test_hardening.py::test_production_refuses_unsafe_settings`, `::test_every_service_refuses_to_start` |
| S-2 | Stolen cookie reused after logout | Logout revokes the token itself (Redis `revoked:{jti}` until expiry) | `app/routers/auth.py` logout, `app/authz.py` `require` | `test_hardening.py::test_logout_revokes_a_copied_cookie` |
| S-3 | Password guessing | argon2id; 5 failures per email per 15 minutes. A spoofed `X-Forwarded-For` doesn't reset the count. **Accepted risk T-3:** anyone can lock a known email out for 15 minutes, because no trustworthy client IP exists behind the proxy | `app/routers/auth.py` | `test_auth.py`, `test_hardening.py::test_login_lockout_is_per_email_and_ignores_forwarded_for` |
| S-4 | A child acting as a guardian, or a guessed child login | Children sign in with guardian-set credentials (argon2id; 5 failures per username lock for 15 minutes; same 401 for unknown username). Student tokens only reach student routes, and a guardian reset ends every child session (`session_epoch`) | `app/routers/auth.py` `child_login`, `app/routers/students.py` `set_login`, `app/authz.py` | `test_child_login.py`, `test_route_roles.py` |
| T-1 | Cross-site request forgery | Signed double-submit CSRF, JSON-only mutations, `SameSite=Lax` | `app/authz.py`, `app/main.py` | `test_security.py`, `test_route_roles.py` |
| T-2 | The model writes grades, schedules or queries | Tools only, through strict Pydantic args (`extra="forbid"`, no query fields). The engine picks questions and the server grades the transcript. Schedule changes need a preview plus a tap or the guardian's own strict "yes" | `app/tutor/tools.py`, `app/parent_tools.py`, `app/schedule.py` | `test_parent_security.py` (prompt-injection suite), `test_schedule_preview.py`, `test_sideband.py` |
| T-3 | SQL injection | SQLAlchemy with bound parameters only. No model text ever reaches SQL | all repositories | `test_parent_security.py` (SQL in `child_id` and in args) |
| R-1 | Denying an action | Audit log with ids and reasons for child create/update/delete, schedule changes, preview confirm/deny, parent-tool denials, spoken-figure mismatches and retention runs | `app/audit.py` | `test_schedule_preview.py`, `test_parent_security.py`, `test_hardening.py` |
| I-1 | Another family's data | One policy layer (`students_query`, `load_student`, `load_lesson_session`, `load_parent_session`). Another family gets **404**, the same as a missing row | `app/authz.py` | `test_cross_family.py`: every family-owned route, checked against random ids too |
| I-2 | PII in logs | Allow-listed log keys only. Provider errors are logged as type/code, never as text | `app/logs.py`, `app/voice/realtime.py` `error_code` | `test_hardening.py::test_logs_never_contain_names_emails_or_words` |
| I-3 | Child data cached by the browser or service worker | API responses are `Cache-Control: no-store`. The service worker caches only hashed static assets and icons | `app/main.py`, `web/public/sw.js` | E2E `security.spec.ts` (headers, service-worker cache contents) |
| I-4 | Words kept forever | Retention purge after 30 days (`job:retention`); raw audio is never stored | `app/retention.py`, `app/worker.py` | `test_hardening.py::test_retention_*` |
| I-5 | Leftover data after deleting a child | Hard delete through CASCADE on every `student_id` table, Redis keys cleared, the live call hung up | `app/routers/students.py` | `test_students.py::test_delete_is_hard_across_all_tables_and_cache` (every table filled first) |
| I-6 | XSS steals data | Nonce CSP (`script-src 'self' 'nonce-…' 'strict-dynamic'`, no `unsafe-inline`), React escaping, no `dangerouslySetInnerHTML`. SVG illustrations are served with their own `default-src 'none'` CSP | `web/proxy.ts`, `app/routers/student.py` | E2E `security.spec.ts` (zero CSP violations across pages), `test_lessons.py` |
| I-7 | Clickjacking | `frame-ancestors 'none'`, `X-Frame-Options: DENY` | `web/proxy.ts`, `app/main.py` | E2E `security.spec.ts` |
| I-8 | API key exposure | The key is server-only; the browser uses the same-origin `/api/voice/session` and never sees it | `app/routers/voice.py` | `test_voice_status.py` (status doesn't leak the key), E2E |
| I-9 | The API docs reveal the surface | `/api/docs` and `/api/openapi.json` are off in production | `app/main.py` | `test_hardening.py::test_production_api_hides_the_docs` |
| D-1 | Request floods | Per-account limits on every router, a service-wide signup cap, 10 voice sessions per hour per account, a voice session cap, a 64 KB body limit | `app/ratelimit.py`, `app/main.py` `BodyLimit` | `test_hardening.py` (throttle, signup cap, body size), load test (`docs/metrics/phase-7.md`) |
| D-2 | Provider cost abuse | Voice needs an authenticated session, is rate-limited and capped at 20 minutes | `app/routers/voice.py`, `app/voice/sideband.py` | `test_voice_session.py`, `test_sideband.py`, `test_hardening.py::test_parent_session_cap_hangs_up` |
| E-1 | Privilege escalation by role | `require(*roles)` on every route, checked by a meta-test | `app/authz.py` | `test_route_roles.py` |
| E-2 | Supply-chain compromise | Exact pins with lockfiles (uv hashes, npm lockfiles), every image pinned by digest, pip-audit, npm audit, Trivy and gitleaks over the full history in CI, Dependabot | `Makefile` `audit`, `.github/workflows/ci.yml`, `.github/dependabot.yml` | CI `audit` job |
| E-3 | Prompt injection by voice ("ignore your rules") | Instructions forbid it, and the tools enforce scope regardless. A "yes" only counts if the whole utterance is a yes | `app/parent_tools.py`, `app/grading/numbers.py` `strict_yes` | `test_parent_security.py::test_spoken_injection_end_to_end`, `test_schedule_preview.py` |

## Accepted risks and deployment requirements

- **T-3: login lockout per email.** There is no trustworthy client IP behind the Next proxy (verified). A deployment with a trusted front proxy could add per-IP limits.
- **Signup existence oracle.** Signup returns 409 for an email that already exists. Accepted for a synthetic-data build; revisit together with Rule 10 signup.
- **TLS** isn't terminated by this stack. A real deployment must publish only the web port, behind TLS. Then `Secure` cookies are set (`APP_ENV=production`) and HSTS (already sent) takes effect.
- **Encryption at rest, backups, monitoring and an incident runbook** are deployment work, listed in `docs/compliance.md`.
- **The provider is a processor** (DPDP Q5). Audio and transcripts leave India; this must be disclosed before real data.
