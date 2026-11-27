# ADR-0005: Auth, sessions, kid mode and the policy layer

- Status: accepted (Phase 1). The owner chose "kid mode replaces the guardian session" on 2026-11-27.
- Date: 2026-11-27
- Spec: AUTH-01 to AUTH-07, SAFE-01, SAFE-03

## Decision
- **Passwords:** argon2id (`argon2-cffi` 25.1.0 defaults), at least 10 characters.
- **Sessions:**
  - The session is a JWT signed with HS256 using `SECRET_KEY`, carrying `sub`, `role`, `fid` (family), `jti` and `exp`.
  - It is stored in the `bg_session` cookie: httpOnly, `SameSite=Lax`, `Secure` when `APP_ENV=production`, `path=/`.
  - Guardian, reviewer and admin sessions last 12 hours. Student sessions last 2 hours.
- **CSRF**, in two layers:
  1. **Signed double-submit.** A readable `bg_csrf` cookie holds HMAC-SHA256(`SECRET_KEY`, `jti`). Every POST, PUT, PATCH or DELETE on a role-gated route must echo it in `X-CSRF-Token`.
  2. **JSON only.** Mutations with a body must be `application/json` (otherwise 415). A cross-site form can't send that without a CORS preflight, and the API never grants one.
- **Email** is checked for shape only, never for deliverability. The app sends no mail, and the demo accounts use the reserved `.test` TLD.
- **Login rate limit:** 5 failures per email and IP within 15 minutes returns 429 (Redis counter).
- **Kid mode (AUTH-03):**
  - When a guardian starts a student session, the API **replaces** `bg_session` with a student-scoped token (`role=student`, `sub=student_id`).
  - On a shared device, the child can't reach guardian pages or APIs. "Return to parent" signs out, and the guardian signs in again.
  - Starting a session needs the current consent version (AUTH-06). So does creating a child profile.
- **One policy layer** (`api/app/authz.py`):
  - `require(*roles)` authenticates the caller, checks CSRF and enforces the role. Every `/api` route either declares it or appears in `PUBLIC_ROUTES`. `tests/test_route_roles.py` checks every route against every role.
  - Family-owned data is only reachable through `students_query`, `load_student` and `family_id_of`, which add `family_id`, plus `student_id` for students. Another family's row returns **404**, exactly like a missing row.
  - Reviewers and admins have no family and can't see child data.
- **SAFE-01:** `synthetic=false` is rejected with 403. A DB CHECK constraint (`students_synthetic_only`) backs this up.
- **SAFE-03:** deleting a child is a hard delete through `ON DELETE CASCADE` across every table with a `student_id` column. It also deletes the `student:{id}:*` Redis keys. The audit row records only ids.
- **Accounts:** reviewer and admin accounts can't sign themselves up. They come from the seed (demo) or from `POST /api/admin/users`.

## Consequences
- A student JWT stays valid until it expires even if the profile is deleted. Every student route reloads the student through `load_student`, so it gets 404 (or 401 from `/api/auth/me`) as soon as the row is gone.
- There's no server-side session store, so logout clears cookies but doesn't revoke a copied token before it expires. That's acceptable for synthetic data in Phase 1. Revisit with a `jti` denylist in Redis during Phase 7 hardening.
