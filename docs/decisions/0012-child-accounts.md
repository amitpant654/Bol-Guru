# ADR-0012: Children sign in with their own username and password (replaces kid mode)

- **Status:** accepted on 2026-11-28 (owner decision).
- **Supersedes:** the kid-mode part of ADR-0005.
- **Amends:** SPEC **AUTH-03**. The spec text says "a guardian starts a student session for their own child". Children now get that same student-scoped session by signing in themselves.
- **Spec:** AUTH-03, AUTH-04, AUTH-06, SAFE-01, SAFE-04.

## Context

Kid mode replaced the guardian's browser session with the child's, so a child could only learn on a device the guardian had just signed in on. The owner wants each child to have their own credentials and learn independently.

## Decision

1. **Credentials.**
   - Each child has a `username` and a password, both chosen by the guardian.
   - The username is unique across the app and case-insensitive. It must be 3–32 characters: letters, digits, `.`, `_` or `-`, starting with a letter or digit. A DB CHECK backs this up.
   - Passwords are at least 10 characters, hashed with argon2id (the same as guardians).
   - Profiles created before this change have no credentials until the guardian sets them.
2. **Guardian management.**
   - Credentials are required when creating a child.
   - `PUT /api/students/{id}/login` sets or resets them. It is guardian-only and goes through the family scope, so another family gets 404.
   - Every change increments `students.session_epoch`. A student token carries the epoch it was issued with (`ver`), and the policy layer (`students_query`, `load_lesson_session`, `/api/auth/me`) only accepts a matching one. So a reset signs the child out everywhere immediately.
   - The audit row `student.login_set` records only which fields changed, never the username or password.
3. **Sign-in.**
   - `POST /api/auth/child-login` with `{username, password}` gives the same 2-hour student-scoped session as before.
   - A wrong username and a wrong password get the same 401.
   - 5 failures per username lock sign-in for 15 minutes.
   - The family's current consent is required (AUTH-06).
   - The sign-in page has two tabs, *Parent / staff* (email) and *Child* (username).
4. **Kid mode is removed.**
   - `POST /api/students/{id}/session` and the *Start session as…* button are gone.
   - The child's page shows **Sign out** instead of *Return to parent*.
5. **Scope is unchanged.** A child sees lessons, tests, revision and their own progress only. Profile, schedule, report, consent and deletion stay with the guardian.
6. **Demo data (development only).** Asha signs in as `asha-demo` and Kabir as `kabir-demo`, both with `DEMO_PASSWORD`. Both appear in the sign-in page's demo box. The demo seed is still refused in production.

## Consequences

- A child can learn on their own device.
- Children now hold credentials. These are child data under DPDP and are managed by the guardian (`docs/compliance.md`).
- A known child username can be locked out for 15 minutes by someone guessing. This is the same accepted risk as for guardian emails (threat model S-3).
- Usernames are unique across the whole app, so a guardian can learn that a username is taken (409). Usernames hold no personal data by convention; the form says to choose one that isn't the child's name.
