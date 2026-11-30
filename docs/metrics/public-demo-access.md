# Public demo access

Owner decision: 30 November 2026, [ADR-0013](../decisions/0013-public-demo-access.md).

`PUBLIC_DEMO_ACCESS=true` plus `SEED_DEMO_DATA=true` allows the sign-in page to advertise the five synthetic logins in production. Production signing secrets, Secure cookies, CSRF, approved-content serving and raw-audio restrictions remain enforced. The explicit opt-in defaults to false for new installations.

The hosted synthetic database was seeded idempotently with the guardian, reviewer, admin, Asha and Kabir. Public staff accounts are read-only; the demo admin cannot inspect another user's audit entries. Existing family scoping remains in force. The shared guardian cannot delete or change the fixed child sign-ins. User-facing copy identifies the shared dataset and staff restrictions.

## Verification

- 12 public-demo policy/configuration tests passed, including deactivation of existing demo identities and sessions when the production opt-in is disabled. The standalone test file was copied to a temporary directory and executed without the repository's destructive database fixture; the test logic is in `api/tests/test_public_demo.py`.
- The actual API was exercised against the existing Supabase and Redis resources using HTTPS ASGI requests with real credentials: all five logins and `/api/auth/me` passed, Secure cookies were present, and public staff mutation attempts returned 403.
- Guardian attempts to delete Asha or change her credentials returned 403. A temporary non-demo audit marker was hidden from the demo admin's results and removed after the check.
- Production health advertised all five logins. A custom demo password remains undisclosed by health responses.
- Frontend: 59 tests, typecheck and ESLint passed, including public-demo table rendering and child credential autofill. Backend: Ruff and mypy passed for the changed modules. Environment/Compose documentation contract passed. Secret scan found no leaks.

The initial demo-enabled Preview `dpl_7xSKX6zjgvq72mffGVjeHwA3VNNr` reached Ready and advertised all five logins. The first Production demo build reached Ready but its API refused startup: the combined environment update had left Production's seed flag false. Logs and a non-secret environment check identified this. Updating Production's seed flag explicitly and checking both flags resolved the configuration mismatch before the final rebuild.

## Final deployed result

- [Production sign-in](https://bologuru-beta-lz0u036wc-amitpant239-2552s-projects.vercel.app/login), deployment `dpl_BcaRiSjR19hZbtGUhWSNbuDTv1nx`.
- [Preview sign-in](https://bologuru-beta-9two5n69r-amitpant239-2552s-projects.vercel.app/login), deployment `dpl_7MdgUu4D8evYoEReS1nte4Vwer4Y`.
- Both hosted health responses advertise the five demo accounts with public access enabled, and report successful database and Redis connections.
- Each of the five accounts successfully signed in through the deployed Production HTTP API, then accessed `/api/auth/me` using its returned cookie. Staff sessions report `demo_read_only: true`. Temporary cookie jars were deleted after each check.
- Unauthenticated access to the Production sign-in URL still redirects to Vercel Authentication with HTTP 302. Existing deployment protection and domain assignment were preserved; public beta release remains a separate step.

## Public access, 30 November 2026

The owner explicitly requested removing protection from all deployments and taking the site live. Project `ssoProtection` is now null. The verified production build `dpl_BcaRiSjR19hZbtGUhWSNbuDTv1nx` was promoted, and the free stable alias [bologuru-beta.vercel.app](https://bologuru-beta.vercel.app) was assigned to it. This supersedes the protected-access status above.

Unauthenticated Production and Preview sign-in requests now return HTTP 200 with the BoloGuru page, without a Vercel login redirect. Public health advertises all five demo logins and reports database/Redis connectivity. Application authentication and demo staff restrictions remain enforced. No OpenAI key was added or worker started; authored content remains subject to its existing review status. This access change is not evidence that the previously unrun voice/content release checks have passed.

## Demo table loading reliability

The owner reported a sign-in screenshot with no demo table. A clean-browser check of the canonical live URL showed all five accounts, so the exact failed request behind that screenshot was not reproduced. Inspection found that the old UI silently discarded any failed `/api/health` request, hiding the whole table even when the response contained demo metadata.

The sign-in page now uses `/api/auth/demo-accounts`, a public, non-cached endpoint that reads configuration without database, Redis or worker checks. The page shows a loading state and a visible Retry button on request failure or malformed metadata, rather than silently disappearing. The production settings and seeded accounts remain authoritative; no client-side fallback accounts were invented.

Deployment `dpl_CNo1s51L9QusF4inSafqJR4V96bc` reached Ready at the canonical site. In a real Chrome test, the first metadata request was deliberately failed and the health endpoint was configured to return 503. The visible retry recovered all five accounts; Asha username/password autofill passed, with two metadata requests and zero health requests. Final public health remained `ok`, with voice and worker healthy.

Verification: 61 frontend tests, TypeScript and ESLint passed; 13 backend demo-policy/metadata tests passed. Ruff, targeted mypy and `git diff --check` passed. The standalone backend tests avoided the destructive integration fixture. Browser screenshot: temporary local artifact `bologuru-demo-fixed.png`; no credentials or raw audio were added to source.

## Exact reported URL identified

After the repeated report, the owner supplied the exact address: the original `h2bx2qc3o` Preview deployment. Comparing that address with the canonical site confirmed its health response has zero demo accounts, while `https://bologuru-beta.vercel.app` has five. The owner was viewing an older deployment with demo access disabled; tests of the canonical URL did not establish the state of that older page. This is the confirmed cause for the supplied URL, superseding the earlier uncertainty about that screenshot.

The canonical `/login` page was opened visibly in the owner's in-app browser. Its actual accessibility state includes the Demo accounts heading, shared password and all five Use buttons. The demo section was brought into view and the tab retained as the deliverable. Share only the stable `https://bologuru-beta.vercel.app/login` address for user access; build-specific Preview addresses can continue to show older application versions. No further application change was needed to resolve this URL mismatch.

Both Preview and Production environment settings enable public demo access. Because resource integration connections were already Preview-only, the CLI refused to change their environments without disconnecting them. The existing preview connection was preserved; Production received server-only database and Redis secrets pointing at the same synthetic demo dataset. Provider credential rotation must refresh those manually mapped secrets as well as the Preview database URL.

No draft variants were approved, no OpenAI key was added, and the worker remains stopped. Deployment authentication remains enabled; this change does not open the unfinished public beta.
