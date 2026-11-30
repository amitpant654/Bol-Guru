# ADR-0013: Synthetic demo access on the public site

- Status: accepted by the owner on 30 November 2026.
- Amends AUTH-07 and DEP-04, and supersedes the launch plan's prohibition on hosted demo accounts.

The owner explicitly requested that the sign-in page retain demo credentials on both the protected preview and eventual public site.

Production may seed and advertise the existing synthetic guardian, Asha, Kabir, reviewer and admin accounts when both `PUBLIC_DEMO_ACCESS=true` and `SEED_DEMO_DATA=true`. The opt-in defaults to false. Production cookies, signing-secret requirements, approved-content serving and raw-audio restrictions continue to apply. A custom demo password is never disclosed by health responses.

Shared public staff credentials cannot grant writable staff authority: the authorization layer denies their mutations, and the demo admin's audit view includes only demo-user activity. Private staff accounts retain their existing permissions. The original demo child sign-ins cannot be deleted or changed through the shared parent account; additional synthetic profiles retain normal controls. Existing family scoping isolates the shared parent/children from other registered families.

This does not approve draft content, enable paid voice, remove deployment protection or open the public beta. The current hosting resources remain synthetic validation resources. User-facing copy explains shared profiles and read-only staff access.

Disabling the public-demo opt-in in production also denies existing demo identities at login and rejects their existing sessions. It cannot turn an already published shared staff account into writable private staff authority.
