# Class 6 pilot implementation

The approved direction is a playful Class 6 pilot across Maths, English and Science, using the existing authored curriculum and backend learning evidence.

## Delivered

- Today recommendations prioritize unfinished checkpoints, overdue revision, next-day practice for incomplete skills, and eligible new objectives. Optional subject priority influences curriculum order. Prerequisite mastery is respected for new recommendations.
- Subjects presents visible skill paths. Progress uses readable cards, pending-check feedback and the latest revision results alongside historical mastery.
- The lesson workspace emphasizes the current material and question, offers answer choices, separates help input, and keeps history and voice settings expandable. Text submission retries retain their attempt key. Active checkpoints preserve the awaiting prompt on resume.
- Explicit student language changes persist through the preferences endpoint and lesson language service. The student home, navigation, progress cards, controls and summaries include Hindi strings.
- Guardian setup progresses through account, consent, learner and ready screens. New UI enrollment offers Class 6. Existing grades remain supported by the API and stored profiles.
- Parent cards summarize the last seven local days using report figures. Report windows, denominators and evidence remain available. Report summaries are authored templates, with pending checks explicit.
- Chapter assessments interleave objectives and prefer questions with fewer previous assessment attempts.
- Reviewers see objective-level approval counts and readiness per locale and can preview the complete authored content for an objective.
- Migration 0009 adds nullable learning_priority. Follow-up practice is derived from saved checkpoints and requires no extra schedule table.

## Verification

- Frontend typecheck passed.
- ESLint passed.
- Vitest passed, 31 tests in eight files.
- Python 3.14 syntax compilation passed for application, migrations and the new regression tests.
- Runtime forbidden-marker scan and git diff whitespace check passed.
- API integration tests, migration execution, Python lint/typecheck and browser E2E were not run. Docker socket access was denied and backend dependencies are unavailable on the host.
- Browser preview was attempted. Binding localhost port 3100 failed with EPERM, so visual rendering, mobile layout and browser accessibility remain unverified.
- Existing Playwright scenarios contain selectors and fixed question-order expectations from the previous UI. They need migration and execution against a working stack.

## Pending validation and remaining improvements

- Teacher and native Hindi review are external requirements. New interface translations also need native review. Existing draft content remains labelled.
- Live voice, transcription, provider grading, recovery, latency and cost require a provider key and a runnable stack.
- Subject-specific English and Science teaching illustrations remain to be authored and reviewed. The existing fraction illustrations remain available.
- Voice-provider status/error strings and some lesson setup messages still need complete Hindi localization.
- Real learner retention and independent-transfer outcomes have not been measured. The product remains restricted to synthetic profiles and adult testers.
- No release or deployment was performed. Migration and full integration validation are required before deployment.
