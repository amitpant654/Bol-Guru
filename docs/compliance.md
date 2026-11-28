# Compliance checklist (SAFE-01): India DPDP Act 2023 and DPDP Rules 2025

> **This is an engineering checklist, not a legal claim and not legal advice.** BoloGuru processes **synthetic child profiles only**. Every profile is forced to `synthetic=true` (API 403, plus the DB CHECK `students_synthetic_only`). No real child's data may be processed until a qualified Indian data-protection lawyer has reviewed this file, the open questions below are answered, and a compliance sign-off exists. That sign-off is outside this build.

- Source analysis, with primary-text URLs, quotes and commencement dates: `docs/research/dpdp.md` (accessed 2026-11-27). The DPDP-NN ids below refer to it.
- The children's obligations (s.9, Rules 10 and 12), notice and consent, fiduciary duties and rights all commence **13 or 14 May 2027 (P3)**. They are not in force today, but they apply to any real launch.

**Status legend:**
- ✅ **done:** implemented and tested.
- ⚠️ **partial:** something exists, but not enough for real data.
- ❌ **required before real child data:** not built.
- ➖ **not applicable** on the current facts.

## Checklist

| ID | Obligation (short) | Status | What exists / what is still needed |
|---|---|---|---|
| DPDP-01/02 | A child is under 18; the guardian is the Data Principal | ✅ | Guardians hold the rights and manage everything. Children have their own sign-in (a username and password), but only the guardian creates, resets or deletes it (ADR-0012); a child can only learn and see their own progress. The username is child data: the form asks for one that isn't the child's real name. |
| DPDP-03 | Verifiable parental consent before any processing | ⚠️ | A versioned consent is required before creating a child or starting a session (AUTH-06; `test_students.py::test_create_requires_consent`). The consent text is a placeholder (`api/app/consent.py`), and nothing verifies the consent comes from a parent. |
| DPDP-04/05 | Rule 10: due diligence that the parent is an identifiable adult (DigiLocker-style token) | ❌ | Signup checks email shape only. Needed: an adult and identity check (Rule 10(1)(a) or (b)), logging the method and the evidence reference. |
| DPDP-06 | Nothing likely to harm the child's well-being | ⚠️ | All lesson content is pre-authored. The voice model speaks authored text and gives an authored deflection for off-topic requests (SAFE-05). There are no streaks, pressure or rewards. Needed: a teacher-reviewed content release (blocker 3) and a model-safety review. |
| DPDP-07 | No tracking, behavioural monitoring or targeted ads | ⚠️ | No ads, analytics, third-party scripts or session replay: the CSP allows only `'self'` (ADR-0011). Mastery and adaptive revision **may** count as behavioural monitoring (lawyer question Q2). |
| DPDP-08/09/10/11 | Narrow exemptions (educational institution etc.) | ➖ | No exemption is assumed (Q1). Comply with all of s.9 by default. |
| DPDP-12/13 | A standalone notice in English or a Schedule-8 language, itemised, with withdraw and complaint routes | ❌ | Needed: a standalone guardian notice page in en-IN and hi-IN. It must itemise the voice stream, transcripts, attempts and mastery, schedule, and guardian identity, name the voice provider, and link to withdrawal and to the Board. |
| DPDP-14 | Re-notice for consent collected before commencement | ➖ | There is no real consent yet. Consent records are versioned (`consents.version`), so re-noticing is possible. |
| DPDP-15/16 | Consent is free, specific and unbundled; a privacy contact is shown | ❌ | Today there is one "I agree" for a single purpose (tutoring and parent reports). Needed: per-purpose unticked choices and a privacy contact on the consent screen. |
| DPDP-17 | Withdrawal as easy as giving consent; stop processing, including processors | ⚠️ | A guardian can hard-delete a child (SAFE-03), which also hangs up any live call. Needed: a separate "withdraw consent" control that blocks sessions, and deletion requests to the voice provider. |
| DPDP-18 | Prove notice and consent | ⚠️ | Consent rows (version, time, guardian) plus the audit log. Needed: the notice version and the Rule 10 method on the same record. |
| DPDP-19 | Consent Managers | ➖ | Optional. |
| DPDP-20 | Lawful purpose only | ✅ | Child data is used only for tutoring and the parent dashboard and assistant. The voice model can't run queries (PARENT-01, ADR-0010). |
| DPDP-21 | Processor contracts; accurate data | ⚠️ | The backend is the only writer of grades, mastery and reports, and the dashboard and voice assistant share one report service (RPT-02). Spoken figures are checked (RPT-03). Needed: signed data-processing contracts with the voice/LLM and hosting providers. |
| DPDP-22 | Erase when consent is withdrawn or the purpose is done, including at processors | ⚠️ | The child's words are purged after `TRANSCRIPT_RETENTION_DAYS` (SAFE-02, `app/retention.py`, tested). Hard delete covers every table and Redis (SAFE-03, tested). Raw audio is never stored, and `STORE_RAW_AUDIO=true` is refused. Needed: provider-side deletion and an inactivity rule. |
| DPDP-23 | Rule 8 three-year inactivity erasure | ➖ | Not a listed class on the text. |
| DPDP-24 | Keep personal data and processing logs for at least 1 year (r.8(3), r.6(1)(e)) | ❌ **conflict** | A 30-day transcript purge and immediate hard delete may conflict with this minimum. A lawyer's view (Q3) and an ADR are needed before real data. The audit log holds ids only and is never purged. |
| DPDP-25 | Security safeguards | ⚠️ | Done: argon2id, httpOnly cookies, CSRF, token revocation, per-account rate limits, a 64 KB request cap, nonce CSP and security headers, a family-scoped policy layer (AUTH-04, with every family-owned route tested), PII-free logs, supply-chain scans (`make audit`) and an audit log. All in `docs/security/threat-model.md`. Needed: TLS termination, encryption at rest for Postgres and backups, tested backups, access-log review and a log retention policy. |
| DPDP-26/27 | Breach notice to each guardian and to the Board within 72 hours | ❌ | Needed: an incident runbook, a guardian notification channel and a report template. |
| DPDP-28 | Published privacy contact | ❌ | Needed: a contact in the app footer and on every reply. `SECURITY.md` covers security reports only. |
| DPDP-29 | Grievance mechanism, answered within 90 days | ❌ | Needed: a guardian grievance form and a published response time. |
| DPDP-30 | Rights: summary, processor list, correction, erasure, nomination | ⚠️ | The guardian sees verified progress with evidence (RPT-01), edits the profile and deletes the child. Needed: a full export, the processor list and nomination. |
| DPDP-31 | Warn that a child must not pose as the parent | ❌ | Needed: a warning at signup (with the Rule 10 check). |
| DPDP-32 | Significant Data Fiduciary duties | ➖ | Not notified. Keep a DPIA-style record anyway (voice data of children). |
| DPDP-33 | Cross-border transfer | ⚠️ | The voice provider processes outside India. This must be disclosed in the notice. Track notifications. |
| DPDP-34/35/36 | Startup exemptions, penalties, the Board | ➖ | s.9 is never exempt. The children's breach tier is up to ₹200 crore. |

## Required before any real child data (summary)

1. Lawyer review of this file, with answers to the questions in `docs/research/dpdp.md` (especially Q1 educational institution, Q2 adaptive learning as monitoring, Q3 retention versus purge, and Q5 the provider's role).
2. Rule 10 parent verification at signup, with the method recorded.
3. A standalone notice (en and hi), per-purpose consent, a privacy contact, withdrawal, grievance handling and rights export.
4. Data-processing contracts with the voice/LLM and hosting providers, plus provider-side deletion.
5. A retention policy that reconciles the 30-day purge with the 1-year log minimum (ADR).
6. Production infrastructure: TLS, encryption at rest, backups, monitoring, an incident runbook and the 72-hour breach procedure.
7. A teacher- and native-speaker-reviewed content release (blocker 3), with `CONTENT_SERVE_MODE=approved_only`. Production refuses drafts (DEP-04).
8. Then, and only then, a documented compliance sign-off that lifts the synthetic-only block (SAFE-01).
