# Parent onboarding journey

Help parents move from the homepage’s Sign up button to a child account that is ready to study. Guide them through account creation, learning preferences, and a suggested schedule in the requested order.

## In scope

1. Start the journey when a parent clicks Sign up on the homepage.
2. Let the parent create their own sign-in credentials.
3. Ask for the child’s name.
4. Show Classes 4–10. Class 6 is selectable; mark the other classes “Coming soon.”
5. Ask which subjects the child will study. Include optional learning goals and preferred starting subject within this step.
6. Ask for the primary learning language.
7. Generate three 20-minute study sessions per week. Require the parent to keep or customize and confirm a valid schedule before continuing.
8. Let the parent create the child’s sign-in credentials.
9. Finish with a “Your child is ready” screen showing the child’s username, subjects, primary language, and weekly schedule. Offer Parent dashboard and Child sign-in buttons.
10. Save completed setup choices to the parent’s account and resume at the unfinished step when they return. Passwords must be entered again after leaving setup.

## Plan acceptance

The user accepted the current plan and requested implementation with “Not now. Proceed with this.” No product questions remain open.

## Existing system

- Signup currently leads to consent, then a single child form. The new journey will replace that sequence while retaining the consent requirement. See [account form](../../web/components/auth-form.tsx) and [child form](../../web/components/child-form.tsx).
- The child form offers Class 6 only because the pilot has lessons for that class. The API accepts Classes 4–10, but those other classes currently have no lessons.
- Available subjects are Maths, English, and Science. Available learning languages are English and Hindi.
- The [schedule editor](../../web/components/schedule-editor.tsx) already supports changing sessions. Schedule generation must be added.
- Child creation currently requires all profile fields and child credentials together. The schedule is saved separately. Child usernames must be unique; passwords require at least 10 characters.
- This build currently supports synthetic child profiles only.

## Agreed design choices

- Include the existing consent acknowledgement within the parent account step to keep the requested visible order. If account creation succeeds but consent fails, resume with consent rather than creating the account again.
- Start with Monday, Wednesday, and Friday at 5 PM in the child profile’s timezone. Rotate selected subjects across the three weekly sessions. Parents can customize these defaults. Preserve custom edits when earlier choices change, and flag sessions for deselected subjects.
- Keep child details and schedule as a draft until the last step. Save the child and schedule together so a failed save cannot leave half of setup complete. Retrying a successful final save must return the same child. A username conflict must preserve earlier choices.
- Keep passwords only in temporary form memory. Store other draft choices against the parent’s account so setup can resume after a refresh or later sign-in.

## Onboarding journey

Use one screen per step, with a visible step indicator and Back and Continue controls. Match the app’s existing light background, violet accents, rounded cards, and mobile layout.

| Step | What the parent does |
| --- | --- |
| 1. Parent account | Enter email and password, and accept the current consent acknowledgement. |
| 2. Child name | Enter the child’s display name, within the current synthetic-profile restriction. |
| 3. Class | Choose Class 6. Show Classes 4–10, with unsupported classes marked Coming soon. |
| 4. Subjects | Select Maths, English, or Science. Optionally add learning goals and choose the starting subject; Default remains available. |
| 5. Primary language | Choose English or Hindi. |
| 6. Schedule | Review three 20-minute weekly sessions. Keep the suggestion or customize days, times, durations, and subjects, then confirm. |
| 7. Child sign-in | Choose a unique username and password, then finish setup. |

The ready screen summarizes the choices and offers Parent dashboard or Child sign-in. Choosing Child sign-in switches away from the parent session only after the parent selects that action.

## Technical approach

Create the parent account and an empty setup draft together. Accept the displayed consent before collecting child information. When account creation succeeds but consent fails, retry consent within step one.

Store the current step and non-password choices in a draft owned by the parent. On refresh or later sign-in, route unfinished parents back to that draft. Existing parents without an onboarding draft keep their current routing.

Add draft read/update operations and a final completion operation. The final operation validates current consent, profile, credentials, and schedule, then creates the child and schedule in one database transaction. Record the completed child ID so retries return the same child. Reject stale draft versions to prevent one browser tab overwriting another silently.

Reuse the existing child-profile validation, schedule editor and schedule writer. Keep draft access restricted to its parent account. A username conflict or failed schedule save leaves the saved setup choices available for correction.

## Implementation steps

Implement these steps in order after the full plan is accepted and implementation is requested. The rollout should include the complete journey so signup never points to an unfinished step.

### 1. Add saved onboarding drafts

Add a database migration for one draft per parent account, including the current step, non-password choices, schedule, version, and completed child ID. Create the initial draft with new parent signup. Add parent-only draft read and update endpoints. Reuse existing consent acceptance within the account step.

Verify that drafts survive a new session, belong only to the correct parent, reject stale updates, and never contain passwords. Check the recovery path where signup succeeds but consent acceptance fails.

### 2. Generate and validate the weekly schedule

Create a repeatable schedule suggestion with three 20-minute sessions. The starting days are Monday, Wednesday, and Friday at 5 PM in the profile timezone. Cycle selected subjects across the three slots; a single selected subject fills all three slots, and two selected subjects share the slots with the first appearing twice. Reuse the schedule editor for customization.

Verify suggestions for one, two, and three subjects. Retain existing duration and overlap checks. Reopening Subjects must preserve customized sessions, identify any removed subjects, and require the parent to resolve invalid sessions before confirming again.

### 3. Save the child and schedule together

Add a completion endpoint that validates the draft, current consent, Class 6 availability, selected subjects, language, unique child username, child password, and confirmed schedule. Reuse existing child creation and schedule-writing rules within one database transaction. Mark the draft complete and keep the child ID for safe retries.

Verify that a failed schedule save creates no child, duplicate usernames preserve setup choices, and repeated completion requests return the same child. Reject unsupported classes and access from other accounts or roles.

### 4. Build the seven-screen journey

Connect homepage Sign up to the new journey. Build Parent account → Child name → Class → Subjects → Primary language → Schedule → Child sign-in. Include optional goals and starting subject within Subjects. Use the shared app styling, a step indicator, Back/Continue controls, inline validation, and visible saving feedback.

Restore saved choices and the unfinished step after refresh or sign-in. Clear password fields after leaving setup. Update routing for unfinished new parents while preserving existing parent flows without a draft.

Verify the requested order, disabled coming-soon classes, subject and language selection, forward/back navigation, save errors, and mobile/keyboard use.

### 5. Finish with the ready screen

Show the child’s username, subjects, primary language, and confirmed schedule. Add Parent dashboard and Child sign-in actions. Keep the parent signed in unless they explicitly choose Child sign-in; then end the parent session and open the child login form.

Verify both destinations, the completed-draft route, and that the ready screen does not display or retain passwords.

### 6. Verify the complete journey

Run database/API tests for ownership, resume, consent recovery, schedule validation, duplicate usernames, and repeated completion. Run frontend checks and the production build. Walk through homepage signup to the ready screen in the browser, including leaving setup midway and returning.

Use synthetic test profiles to verify that one completed journey produces exactly one child with the selected preferences and saved schedule. Confirm both ready-screen destinations and unchanged access for existing accounts.

## Acceptance checks

- Homepage Sign up opens the journey, and every required field appears in the requested order.
- Class 6 can be selected; the other listed classes cannot be finalized.
- Optional goals and starting subject appear within Subjects without adding a separate step.
- The suggested schedule has three 20-minute sessions, uses selected subjects, and can be customized before confirmation.
- Refresh or later sign-in restores the saved step and choices without restoring passwords.
- Returning to Subjects preserves customized schedule choices and identifies sessions for removed subjects.
- A duplicate username, interrupted request, or repeated final submission cannot lose earlier choices or create duplicate children.
- Setup ends at the ready screen with both destination choices.
- The journey works on narrow screens, supports keyboard use, and keeps errors beside the relevant fields.

## Implementation and verification

Implemented locally with migration 0010 and deployed to the local Docker stack. Homepage Sign up now opens the seven-step journey; existing API signup clients retain their previous behavior.

Validation passed: 87 backend tests covering onboarding, authentication, role boundaries, child management, and migrations; 51 frontend tests; lint, TypeScript checks, and the production build. A browser walkthrough verified signup, every step, reload recovery, customized time and duration, password re-entry, the ready summary, the parent dashboard, and successful child sign-in to Study. The verification used a synthetic profile and ended signed out on the homepage.
