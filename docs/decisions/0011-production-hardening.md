# ADR-0011: Production hardening (Phase 7)

- Status: accepted (Phase 7, 2026-11-28).
- The owner decided the licence (MIT for code, CC BY 4.0 for `content/`), that the repo stays private for now, and that a static-only service worker is added. The rest are the approved plan's choices.
- Spec: SAFE-01..05, DEP-01..06, OBS-01..03, AUTH-04, AUTH-02 (revocation, deferred in ADR-0005).
- Evidence: `docs/research/security.md` (verified 2026-11-28); threat model: `docs/security/threat-model.md`.

## Decisions

1. **DEP-04 production refusals.**
   - `app.config.unsafe_config` is checked by the API (at import), the worker and the migrate/seed job before they do anything.
   - In production it refuses:
     - the default `SECRET_KEY`, or any secret under 32 characters;
     - `CONTENT_SERVE_MODE=allow_drafts`;
     - `SEED_DEMO_DATA=true`.
   - In every environment it refuses `STORE_RAW_AUDIO=true` (raw audio is never stored) and a retention under 1 day.
   - Production also turns off `/api/docs` and `/api/openapi.json`.
   - Compose passes one app configuration to all three services, so they can't disagree.
2. **SAFE-02 retention.**
   - `job:retention` runs hourly under a Redis lock.
   - After `TRANSCRIPT_RETENTION_DAYS` (30) it nulls `attempts.answer_text`, removes `evidence.model_evidence`, and deletes `doubt_gaps` rows.
   - Verdicts, tags and ids stay, so mastery and reports remain correct; they never read the words.
   - The audit row records counts only.
   - Whether this conflicts with DPDP's 1-year log minimum is lawyer question Q3 (`docs/compliance.md`).
3. **Token revocation.**
   - Logout writes `revoked:{jti}` to Redis, with a TTL until the token's expiry. `require` refuses revoked tokens.
   - Deleting a child already returns 404 to its student token, because routes reload the profile (ADR-0005).
4. **Rate limits are per account, not per IP.**
   - Verified: behind the Next.js proxy, every request comes from the web container. A client-sent `X-Forwarded-For` passes through unchanged, so the IP can't be trusted.
   - Fixed windows per minute, per signed-in account:

     | Router | Limit |
     |---|---|
     | lessons | 240 |
     | student, students, parent | 120 each |
     | review, admin | 300 |
     | voice | 30, plus 10 sessions per hour |
     | consent | 30 |

   - Signup has a service-wide cap of 120 per minute. Login allows 5 failures per email per 15 minutes; the lockout is an accepted risk, see the threat model.
   - The load test (`docs/metrics/phase-7.md`) shows a normal flow is never limited, while a scripted child firing about 300 lesson requests a minute is.
5. **Request size:** 64 KB for any mutation. The largest real body is an SDP offer of up to 20,000 characters. Bodies are checked by `Content-Length`, and a streamed body is buffered up to the limit, then answered with 413.
6. **Logs:** allow-listed keys only. The provider's error body is never logged; only its `type/code` is. A test drives signup, a lesson, a doubt and a rejected voice call with sentinel strings and asserts none of them reaches a log line.
7. **Web security headers.**
   - `web/proxy.ts` (Next 16's renamed middleware) sends a fresh-nonce CSP:
     - `script-src 'self' 'nonce-…' 'strict-dynamic'`, and `style-src 'self' 'nonce-…'`, with no `unsafe-inline`;
     - `connect-src 'self'`, `frame-ancestors 'none'`;
     - plus `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy: same-origin`, `Permissions-Policy: microphone=(self), camera=(), geolocation=()` and HSTS. Browsers ignore HSTS over plain http, and it takes effect behind TLS.
   - Nonces need dynamic rendering, so the root layout calls `connection()`. The report meter became SVG attributes, so no inline style is needed.
   - `'unsafe-eval'` is added only in development, as the Next docs require.
   - WebRTC media and the data channel are peer-to-peer, and no CSP directive we set governs them. The E2E voice-path specs run under this CSP with no violations.
8. **API responses** carry `Cache-Control: no-store`, `nosniff`, `X-Frame-Options: DENY` and a same-origin referrer policy.
9. **Service worker** (`web/public/sw.js`).
   - Cache-first only for `/_next/static/*` (content-hashed) and the icons.
   - Every other request (pages, all of `/api/*`, SSE) isn't intercepted at all, so it is never cached.
   - It registers only in a secure context.
10. **Supply chain.**
    - Every image is pinned by `tag@sha256` (compose, the Dockerfiles, the Makefile and CI).
    - `make audit` runs four checks:
      - `pip-audit` 2.10.1 over the hashed `uv export` of `uv.lock`;
      - `npm audit --audit-level=high` for web and e2e;
      - Trivy 0.76.2 over every **deployed** image (api, which is also used by worker and migrate; web; db; redis), failing on fixable HIGH or CRITICAL issues;
      - gitleaks over the full history.
    - CI runs `make audit` as its own job. Dependabot opens weekly update PRs for uv, npm, docker and github-actions.
    - **Fixes the first scan required:**
      - The api runtime image no longer contains the uv build cache or the system pip; pip's vendored urllib3 and msgpack were the only Python findings. It also takes the Debian libzstd1 security update.
      - The web runtime image drops the bundled npm, whose own undici and brace-expansion copies were flagged.
      - Postgres is built from a thin `db/Dockerfile` on the pinned pgvector image. It applies the Debian krb5, zlib and zstd fixes, runs as `postgres` from the start, and removes the upstream `gosu` binary, whose Go runtime held the remaining findings, including one CRITICAL. A fresh volume initialises and becomes healthy (verified).
    - The e2e image is test-only (never deployed or exposed). It isn't image-scanned; `npm audit` covers its dependencies.
11. **AUTH-04 is now structural.**
    - `test_cross_family.py` enumerates every route with a family-owned id (`student_id`, `session_id`, `preview_id`) and calls it as another family with a real id. It expects 404, the same as for a random id.
    - It fails if a new route's path parameter isn't classified.
12. **Licence:** MIT (`LICENSE`) for code, CC BY 4.0 (`content/LICENSE`, the official legal code) for authored content.

## Consequences

- Every page is rendered dynamically, so there is no static optimisation. That is acceptable at this scale; see the load test.
- Real deployments need a TLS front door that publishes only the web port. Per-IP limits would need a trusted proxy that sets `X-Forwarded-For`; none exists in this stack.
- A new HIGH or CRITICAL CVE in a base image fails CI until the image is updated (Dependabot) or the issue is justified in `.trivyignore`.
