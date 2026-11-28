# Security hardening: verified facts (Phase 7)

Everything here was accessed on **2026-11-28**. Version picks follow the rule in `docs/research/docker.md`: the latest stable release published on or before 2026-11-13. Anything that could not be verified is marked **UNVERIFIED**.

## A. Content-Security-Policy in Next.js 16 (App Router)

Sources:
- https://nextjs.org/docs/app/guides/content-security-policy (lastUpdated 2026-03-20)
- https://nextjs.org/docs/app/api-reference/file-conventions/proxy (lastUpdated 2026-11-18)
- https://nextjs.org/docs/app/api-reference/config/next-config-js/headers (lastUpdated 2026-06-30)

**Nonces**
- "Next.js applies nonces during **server-side rendering**, based on the CSP header present in the request."
- "During rendering, Next.js parses the `Content-Security-Policy` header and extracts the nonce using the `'nonce-{value}'` pattern."
- The documented example sets the CSP on both the request headers and the response, in `proxy.ts`.

**Dynamic rendering**
- Nonces need it: "you **must use dynamic rendering to add nonces**".
- With nonces, "Static optimization and Incremental Static Regeneration (ISR) are disabled".
- `await connection()` from `next/server` forces dynamic rendering.
- "Partial Prerendering (PPR) is incompatible with nonce-based CSP."

**`unsafe-eval`**
- Development: "In development, `'unsafe-eval'` is required because React uses `eval`…"
- Production: "`unsafe-eval` is not required for production."

**`proxy.ts`**
- Middleware is renamed in Next 16: "The `middleware` file convention is deprecated and has been renamed to `proxy`" (v16.0.0).
- It must live in the project root (or in `src`).
- "The `runtime` config option is not available in Proxy files."

**`headers()`**
- It returns `[{ source, headers: [{ key, value }] }]`.

## B. CSP directives and WebRTC

**media-src**
- Source: https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Content-Security-Policy/media-src
- It covers "loading media using the `<audio>` and `<video>` elements". `srcObject`/MediaStream is not mentioned: **UNVERIFIED** whether media-src applies.
- Our audio uses `srcObject`. The E2E voice and fault specs running under the CSP are the practical check.

**connect-src**
- Source: https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Content-Security-Policy/connect-src
- It covers `fetch`, `XMLHttpRequest`, `WebSocket`, `EventSource`, `sendBeacon` and `fetchLater`. RTCPeerConnection is not listed.
- Our browser makes HTTP calls only to its own origin (`/api/*`, including SSE). The SDP offer goes to `/api/voice/session`, and media and the data channel are peer-to-peer.

**`webrtc` directive**
- Source: CSP3 Working Draft of 27 October 2026, https://www.w3.org/TR/CSP3/#directive-webrtc
- The draft defines a `webrtc` directive (`'allow'`/`'block'`).
- Browser support was not found: **UNVERIFIED**. We don't set it, because setting it to `'block'` would break voice.

**frame-ancestors**
- Source: https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Content-Security-Policy/frame-ancestors
- "This directive is not supported in the `<meta>` element."
- `'none'` "is similar to `X-Frame-Options: deny`".

**X-Frame-Options**
- Source: https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/X-Frame-Options
- `DENY`: "The document cannot be loaded in any frame, regardless of origin".

**Permissions-Policy**
- Sources: https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Permissions-Policy and `/microphone`
- Syntax: `Permissions-Policy: <directive>=<allowlist>`, for example `microphone=(), geolocation=()`.
- `self` allows the feature in this document and in same-origin frames. `()` disables it.
- "The default allowlist for `microphone` is `self`."
- A blocked feature makes `getUserMedia()` reject with `NotAllowedError`.
- MDN flags the header as limited availability (not Baseline), so it is defence in depth only.
- `camera=()` follows the documented `()` form, but the camera page itself was not fetched.

## C. Client IP behind the Next.js proxy (verified empirically)

**uvicorn 0.54.0**
- `uvicorn --help` in the api image, run 2026-11-28.
- `--proxy-headers`: "Enable/Disable X-Forwarded-Proto, X-Forwarded-For to populate url scheme and remote address info".
- `--forwarded-allow-ips`: "Defaults to the $FORWARDED_ALLOW_IPS environment variable if available, or '127.0.0.1,::1'."
- The www.uvicorn.org docs were unreachable (DNS failure), so the installed package's own help text is the source.

**Next.js rewrites**
- The rewrites page (https://nextjs.org/docs/app/api-reference/config/next-config-js/rewrites, lastUpdated 2026-09-28) does **not** document forwarded headers.
- **Empirical test (2026-11-28):** a throwaway echo server replaced `api` on the compose network, and requests were sent through `http://localhost:3000/api/...`.
  - The rewrite sends `host: api:8000` and `x-forwarded-host: localhost:3000`.
  - It adds **no** `X-Forwarded-For`, and the API sees the web container's IP.
  - A client-sent `X-Forwarded-For: 6.6.6.6` is passed through unchanged, so it can be spoofed.

**Consequence (ADR-0011)**
- Without a trusted front proxy, the API can't know the real client IP. Every caller looks like the web container.
- So rate limits key on the account (email, user id, student id), not the IP. The signup cap is service-wide.

## D. Supply-chain tools

**pip-audit 2.10.1** (released Jun 10, 2026)
- Source: https://pypi.org/project/pip-audit/
- Usage: `pip-audit -r requirements.txt`. With hashes, `--require-hashes` is implied, and `--disable-pip` "can only be used with hashed requirements files or if the `--no-deps` flag has been provided".
- Exit codes: `0` means no known vulnerabilities, `1` means one or more found.
- **uv.lock is not read directly:** "only `pyproject.toml` and `pylock.*.toml` are supported."
- So we export the lock first: uv 0.13.8 `uv export --frozen --format requirements-txt`, which includes hashes (`uv export --help`, run in the api image).

**Trivy 0.76.2** (released 2026-11-05, https://github.com/aquasecurity/trivy/releases)
- The image `aquasec/trivy:0.76.2` and `ghcr.io/aquasecurity/trivy:0.76.2` resolve to the same digest `sha256:8f6bb947dbc528902e11f2f5be52f7b519f6a39d5d148f41166f2040499768fb` (`docker buildx imagetools inspect`).
- Flags (https://trivy.dev/latest/docs/references/configuration/cli/trivy_image/):
  - `--severity`: "severities of security issues to be displayed";
  - `--exit-code`: "specify exit code when any security issues are found";
  - `--ignore-unfixed`: "display only fixed vulnerabilities".
- Local images (https://trivy.dev/latest/docs/target/container_image/): "Trivy tries to looks for the specified image in your local Docker Engine". The socket path can be overridden with `DOCKER_HOST`.

**npm audit**
- It ships with npm in the pinned node image (no extra tool).

**@axe-core/playwright 4.14.0** (published 2026-10-15T13:33:17Z, `npm view @axe-core/playwright time`)
- 4.14.1 (2026-11-24) is too new under the rule.
- npmjs.com returned 403 to the fetcher, so the registry metadata is the source.

**Dependabot**
- Source: https://docs.github.com/en/code-security/dependabot/working-with-dependabot/dependabot-options-reference
- Ecosystem values: `uv`, `npm`, `docker`, `github-actions` (verbatim from the table). `docker-compose` is from a summary only: **UNVERIFIED**, so it isn't used.

**Status badge**
- Source: https://docs.github.com/en/actions/monitoring-and-troubleshooting-workflows/monitoring-workflows/adding-a-workflow-status-badge
- Format: `https://github.com/OWNER/REPOSITORY/actions/workflows/WORKFLOW-FILE/badge.svg`, with `?branch=` optional.

## E. Licences

- **MIT:** https://opensource.org/license/mit (SPDX `MIT`). The full text is copied verbatim into `LICENSE`.
- **CC BY 4.0:** https://creativecommons.org/licenses/by/4.0/legalcode.txt (plaintext legal code, HTTP 200). The deed is at https://creativecommons.org/licenses/by/4.0/. The legal code is copied verbatim into `content/LICENSE`.

## F. Image digests (`docker buildx imagetools inspect`, 2026-11-28T09:57Z)

The tags are unchanged from `docs/research/docker.md`. Only the digests are new.

| Image tag | Index digest |
|---|---|
| `pgvector/pgvector:0.8.7-pg18-trixie` | `sha256:ab49524d18df7200b74ac9a475e1db6297fc1eb57da4c214c63d10ecc4b754fa` |
| `redis:8.10.3-alpine3.23` | `sha256:7958cfbb9d152f87dadfbc89f1b0b15938f0b81ff8982feb327476f4911935c3` |
| `python:3.14.10-slim-trixie` | `sha256:f57c4c23b985d95deea5bc5249e2f9c8a512b4cc9d5d3fd31900cbd2f5f0a604` |
| `node:26.13.1-alpine3.24` | `sha256:6bd9ab43c0ec0190ca7b2d193906cb8b7edf6e7f4afa43ddeccd6452710bffb5` |
| `mcr.microsoft.com/playwright:v1.65.0-noble` | `sha256:9beb546099e11f52d62e505537914870e01a67e0e6b00ae41da4775324e73dbe` |
| `ghcr.io/astral-sh/uv:0.13.8` | `sha256:5cc1805e2426484abca4ad46ea783bab281fdb225fd82d8ce6d66a81254bac85` |
| `zricethezav/gitleaks:v8.30.1` | `sha256:c00b6bd0aeb3071cbcb79009cb16a60dd9e0a7c60e2be9ab65d25e6bc8abbb7f` |
| `aquasec/trivy:0.76.2` | `sha256:8f6bb947dbc528902e11f2f5be52f7b519f6a39d5d148f41166f2040499768fb` |
