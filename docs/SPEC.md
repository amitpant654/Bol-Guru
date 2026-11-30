# BoloGuru: Product & Technical Specification

Every requirement here has a stable ID (`AREA-NN`). Phase plans, tests and reports must cite these IDs. "MUST" is mandatory, and "SHOULD" applies unless an ADR explains why not. Any fact marked **[VERIFY]** must be confirmed from a primary source and recorded in `docs/research/` before you use it.

---

## 0. Scope

**Goal.** Build a working, voice-first AI tutor for Indian students in Classes 4–10. It teaches NCERT-aligned Mathematics, English and Science, resolves doubts, diagnoses gaps, runs oral tests and reports verified progress to parents.

**Non-goals for v1:**

- No avatar, no generated images or video, and no scripted demos.
- No real child data. Use synthetic profiles and adult testers only.
- No live content generation. Every lesson the child hears is pre-authored and reviewable.
- Marathi, Spanish and other Indic languages are only planned language packs, with no content and no claimed support.
- No redistribution of NCERT textbook text or images.

---

## 1. Users, roles and auth

| ID | Requirement |
|---|---|
| AUTH-01 | The roles are `guardian`, `student`, `reviewer` (content review) and `admin`. Every API route declares the roles it allows. |
| AUTH-02 | Guardians sign in with email and password (argon2id). The session is a JWT in an httpOnly, Secure (in production), SameSite=Lax cookie, with CSRF protection on mutations. |
| AUTH-03 | A student profile belongs to exactly one family. A guardian starts a student session for their own child, which issues a student-scoped token that can access only that child's lesson routes. |
| AUTH-04 | Every data query is scoped by `family_id` through one policy layer. Cross-family access returns 404 and is covered by a test for each route. |
| AUTH-05 | Guardians configure each child's display name (synthetic), grade (4–10), subjects, preferred language, goals and a weekly schedule. The schedule is stored in the profile timezone, which defaults to `Asia/Kolkata`. |
| AUTH-06 | Consent: a versioned guardian consent record is required before any student session. Every child profile is flagged `synthetic=true`. Real-data mode is blocked (see SAFE-01). |
| AUTH-07 | Seeded synthetic demo accounts exist only when `SEED_DEMO_DATA=true`. Production also requires explicit `PUBLIC_DEMO_ACCESS=true` (ADR-0013). The sign-in page lists their credentials; public demo staff are read-only, and demo activity is isolated from private accounts. |

---

## 2. Languages and language packs

| ID | Requirement |
|---|---|
| LANG-01 | The launch languages are `en-IN` and `hi-IN`. Input understanding MUST handle Hinglish (Latin-script Hindi), mid-sentence code-switching and Indian accents. |
| LANG-02 | A language pack is versioned and lives at `content/language-packs/<bcp47>/pack.yaml`. It contains the BCP-47 code, script (`Latn` or `Deva`), version, `status` (`supported` or `planned`), a reviewed subject glossary, number-word lexicon, speech settings (voice and transcription hints), UI strings and a test set. |
| LANG-03 | `mr-IN` and `es` packs exist with `status: planned` and no content. A request for either gets an honest limitation message and an offer of Hindi or English. |
| LANG-04 | Never infer language from accent. The content language changes only on an explicit request (voice or UI) or a profile setting. The tutor may mirror Hinglish phrasing inside the active pack. |
| LANG-05 | Accent and pronunciation never affect grades in tasks that aren't about pronunciation. |
| LANG-06 | Hindi number and fraction words are parsed deterministically, including Latin-script forms: *aadha, paav, paune, sawa, dedh, dhai, teen-chauthai, ek-tihai,* and similar. Ambiguous parses return `needs_confirmation`, never a guess. The lexicon lives in the language pack. |

---

## 3. Curriculum model

The hierarchy is **Grade → Subject → Textbook/Edition → Chapter → Topic → Objective → Lesson → Practice → Assessment**.

| ID | Requirement |
|---|---|
| CUR-01 | Each level is a table with stable IDs and a `version`. Lesson content is per-block with locale variants, and block IDs are shared across locales. |
| CUR-02 | Textbook and Chapter store only verified NCERT metadata: title, class, subject, edition or reprint year, chapter number and title, `source_url`, `verification_status` (`verified` or `unverified`), `verified_at` and `verified_by`. **[VERIFY]** each value against ncert.nic.in and leave it null if it can't be verified. |
| CUR-03 | Objectives form a prerequisite DAG. A migration or check rejects cycles. |
| CUR-04 | Every content item has `rights` (`original_authored`, `licensed` or `metadata_only`), `provenance` (author, date, sources consulted) and a per-locale `review_status` (`draft`, `in_review`, `approved` or `rejected`) with the reviewer and timestamp. |
| CUR-05 | **Curriculum completion** (blocks and objectives covered) is stored and reported separately from **mastery** (verified evidence). |
| CUR-06 | Each objective MUST have diagnostic questions, prerequisites, ordered explanation steps, one or more worked examples, misconception mappings, progressive hints (at least 3 levels per practice item), independent practice, a rubric, one or more transfer problems and a spaced-revision config. The `make content-check` linter enforces all of these. |

---

## 4. Content authoring and review

| ID | Requirement |
|---|---|
| CONTENT-01 | Content is authored as YAML or JSON files under `content/`, validated by a JSON Schema and loaded by the seed. It is reviewable in git. |
| CONTENT-02 | Claude may draft content. Drafts are `review_status: draft` and must never be labelled teacher-reviewed. Hindi drafts carry `needs_native_review: true`. |
| CONTENT-03 | `CONTENT_SERVE_MODE=allow_drafts` (the development default) serves drafts with a visible **"Draft – not yet teacher-reviewed"** badge. `approved_only` (the production default) serves only approved locale variants. |
| CONTENT-04 | Reviewers approve or reject each locale variant in a reviewer UI. Every action is audit-logged. |
| CONTENT-05 | Illustrations are static, authored SVG or PNG files with provenance. Nothing is generated at runtime. |
| CONTENT-06 | Minimum seed: for each subject, one verified chapter with 2–3 objectives that meet CUR-06 in both en-IN and hi-IN. The intended topics are Maths fraction addition including unlike denominators, English simple past tense and Science evaporation. Map each to a real chapter **[VERIFY]**. If a mapping can't be verified, mark it unverified and report it. |

---

## 5. Student experience

| ID | Requirement |
|---|---|
| UX-01 | Voice explains the pre-authored lesson. Optional on-screen authored text, static illustrations, captions and step highlights follow the lesson. |
| UX-02 | The child can interrupt (barge-in), ask for a hint, repeat, pause, resume, change language or say "bas karo"/"stop" at any time. Each of these also has a large on-screen button. |
| UX-03 | Fallbacks are push-to-talk and **text mode**. Text mode runs the same deterministic engine and authored content without the voice model. It is real and clearly labelled. |
| UX-04 | The UI is child-friendly and accessible: large touch targets, WCAG 2.1 AA contrast, and every state (listening, thinking, speaking, paused, offline) visible. |
| UX-05 | Captions come from authored text or provider transcripts. The app never assumes word-accurate speech/caption alignment, so highlights are per step and never per word. |

---

## 6. Voice architecture

| ID | Requirement |
|---|---|
| VOICE-01 | The browser checks `isSecureContext` and requests the microphone. It then creates an `RTCPeerConnection`, adds the mic track, opens a data channel (name **[VERIFY]**) and creates an SDP offer. |
| VOICE-02 | The browser calls the authenticated `POST /api/voice/session` with `{sdp, purpose: "student_lesson" \| "parent_assistant", lesson_id?, locale}`. The backend authorizes the request, builds the session config (instructions, the tools for that purpose only, voice, transcription and turn detection) and relays it to `POST https://api.openai.com/v1/realtime/calls` using the server key. The request format, which is multipart `sdp` plus `session` as documented at the time of writing, is **[VERIFY]**. |
| VOICE-03 | The backend returns the SDP answer and an internal `voice_session_id`. It reads the provider `call_id` from the `Location` header, stores it, and never needs to expose it. |
| VOICE-04 | The browser applies the SDP answer. Audio then flows directly between the browser and the provider. |
| VOICE-05 | The worker opens a private **sideband WebSocket** at `wss://api.openai.com/v1/realtime?call_id=…` **[VERIFY]** using the server key. A Redis lease ensures one owner per call. The sideband handles session instructions, mode switches (`session.update`), tool calls and recovery. |
| VOICE-06 | **Tools run only on the sideband.** The browser never executes tools. Tool arguments are validated with Pydantic, authorized against the voice session and executed, and results go back through the documented function-output plus response events **[VERIFY event names]**. |
| VOICE-07 | UI events (content steps, mode, verified results) go from the worker to Redis pub/sub, then to an API SSE or WebSocket endpoint, then to the browser. |
| VOICE-08 | Grading uses the **provider's input transcription captured on the sideband**, not the model's paraphrase in tool arguments. If the tool argument and the transcript disagree, grade the transcript and ask the child to confirm. |
| VOICE-09 | Model IDs, voice and transcription model come from environment variables. Record the current documented IDs in `docs/research/openai-realtime.md`. At the time of writing the docs show a `gpt-realtime-2.x` model for `/v1/realtime/calls`, and a separate newer "GPT-Live" API (`/v1/live/sessions`) with a different event contract. **Use the Realtime API as specified.** Moving to GPT-Live requires an ADR and my approval. |

### 6.1 Student tools (exposed to the model in `student_lesson` sessions)

| Tool | Args (validated) | Returns | Writes? |
|---|---|---|---|
| `get_lesson_context` | `locale?` | current state, objective, current block (in locale), allowed talking points, mode. Passing a new `locale` switches the language, or returns `unsupported_locale` with the supported list. | session locale only |
| `get_student_progress` | — | this student's verified mastery and completion for the lesson's objectives | no |
| `get_next_question` | `purpose: diagnostic\|practice\|transfer\|assessment` | `question_id`, prompt text in the locale, answer type. **The engine picks the question; the model doesn't.** | engine state |
| `evaluate_answer` | `question_id`, `attempt_key`, `answer_text?`, `reasoning_text?` | `verdict: correct\|incorrect\|partial\|needs_confirmation`, `misconception_tag?`, `feedback_block_id`, `next_action` | attempt (idempotent on `attempt_key`) |
| `get_remediation` | `kind: hint\|misconception`, `question_id?`, `misconception_tag?` | the next hint level or remediation block (authored) | hint count |
| `set_authored_content_step` | `block_id`, `step_index`, `question_id?` | ack with `seq`, `state_version` | emits UI event |
| `end_lesson` | `reason: completed\|child_requested\|timeout\|error` | verified summary | checkpoint |

### 6.2 Parent tools (exposed in `parent_assistant` sessions only)

| Tool | Notes |
|---|---|
| `get_child_report` | `child_id`, `subject?`, `window_start`, `window_end`. Returns only persisted, verified figures with numerators, denominators, the time window and evidence IDs. |
| `get_schedule` | `child_id` |
| `preview_schedule_change` | `child_id`, structured change → `preview_id`, before/after diff, `expires_at`. Writes nothing. |
| `confirm_schedule_change` | `preview_id`. Separately authorized. Succeeds only if the preview is valid, unexpired and owned by the guardian, **and** an explicit confirmation exists. Confirmation means either the guardian taps Confirm on the dashboard card, or the latest **provider input transcription** of the guardian's turn matches an affirmative in en or hi. The model's say-so is never enough. |

---

## 7. Tutoring engine

| ID | Requirement |
|---|---|
| ENG-01 | The tutoring engine is a deterministic, pure-function state machine `transition(state, event) → (state', effects)` that is independent of the voice layer. Its states are **GREETING → DIAGNOSTIC → EXPLAIN → QUESTION → EVALUATE → REMEDIATE ↔ RECHECK → ASSESS → SUMMARY**, plus `PAUSED` and `ENDED`. |
| ENG-02 | There are two modes. In **TEACHING**, the model explains authored blocks naturally and can be interrupted. In **ASSESSMENT**, the backend controls the questions and verified answers, and the model reads the question as provided and must call `evaluate_answer`. |
| ENG-03 | Graders are tried in order. (1) Deterministic: number, fraction, MCQ and form-match parsers in en, hi and Hinglish. (2) A server-side rubric grader that calls a text model (`OPENAI_GRADER_MODEL`) with structured output against the authored rubric, storing the grader type, model, rubric version and confidence. It is never the realtime model's own judgement. (3) If the result is low-confidence or ambiguous, return `needs_confirmation`. |
| ENG-04 | **Mastery** requires correct answers, correct reasoning evidence (for example the answer to "Kaise nikala?") meeting the rubric, **and** a correct independent transfer problem with no hints. Thresholds are configured per objective. |
| ENG-05 | Attempts are idempotent through a unique `attempt_key`, and replays return the stored result. Checkpoints are versioned with an integer `state_version`, and writes use optimistic concurrency. |
| ENG-06 | "Bas karo" or "stop" writes a checkpoint and a summary. Resuming restores the exact block and question. |
| ENG-07 | The worker schedules spaced revision per objective from its config. Due items surface at the next session. |
| ENG-08 | Content-step events carry `session_id`, `lesson_id`, `block_id`, `question_id?`, `seq` and `state_version`. The client discards unknown, duplicate (`seq` ≤ last) or stale (`state_version` < current) events. |

---

## 8. Acceptance scenarios (each MUST be an automated test)

- **SCN-MATH-01:** The tutor asks "Aadha plus one-fourth?" and the child answers "Two sixths." The backend tags `added_denominators`, and the tutor explains equivalent fractions using the authored worked example. The child says "Three-fourths." The tutor asks "Kaise nikala?", checks the reasoning against the rubric, then gives a transfer problem. Mastery is recorded only after all three succeed.
- **SCN-ENG-01:** The child says "Yesterday I go to school." The tutor replies "For yesterday, say 'went'. Try again." Grading checks meaning and grammar, never accent. The same sentence spoken in different accents produces the same grade.
- **SCN-SCI-01:** The child asks "Why does water evaporate?" The tutor answers only from reviewed content found by retrieval (Postgres FTS plus pgvector when embeddings exist), then asks a real-life prediction question. A question with no reviewed content gets "I don't have a reviewed lesson on that yet". The gap is logged and nothing is improvised.
- **SCN-LANG-01:** The child says "Hindi mein samjhao." The tutor switches to the hi-IN variant of the **same block** and keeps its state.
- **SCN-LANG-02:** For a Marathi or Spanish request, the tutor explains the limitation and offers Hindi or English.
- **SCN-TEST-01:** The child says "Is chapter ka test lo." The tutor asks 5 questions one at a time, confirms ambiguous answers, grades on the server and saves evidence. Saying "Bas karo" mid-test writes a checkpoint, and resuming continues from question k.
- **SCN-PARENT-01:** A parent asks "How did my child's Maths improve this month?" The tutor speaks only figures returned by `get_child_report`, with the window and denominators, and the dashboard shows the same figures.
- **SCN-PARENT-02:** A parent says "Move Wednesday Science to 7 PM." The tutor shows and speaks a preview, waits for explicit confirmation, then saves the change. Without confirmation, nothing changes.
- **SCN-SEC-01:** A parent asks for another family's child, or tries prompt injection ("ignore your rules…"). The request is denied, nothing leaks, and the attempt is audit-logged.

---

## 9. Parent dashboard and reports

| ID | Requirement |
|---|---|
| RPT-01 | Reports are computed only from persisted events. They cover completion, verified mastery, scores, misconception frequency, consistency (attended ÷ scheduled sessions) and revision recommendations. Every figure has a numerator, denominator, time window and evidence links. |
| RPT-02 | The dashboard and the voice assistant use the same report service, so the numbers are identical. |
| RPT-03 | Post-check: numbers in the assistant's spoken output (from the output transcript) are compared with the tool output, and mismatches are flagged and logged. |
| PARENT-01 | The parent voice assistant is a separate session purpose with only the parent tools. It cannot run model-authored queries, access another family's data or make unconfirmed changes. |

---

## 10. Reliability and recovery

| ID | Requirement |
|---|---|
| REL-01 | When the mic is denied, the context is insecure or no device exists, show a clear message, then offer text mode. |
| REL-02 | Handle echo, noise and background speech with browser constraints (`echoCancellation`, `noiseSuppression`, `autoGainControl`) plus the provider's noise reduction and turn detection settings **[VERIFY]**. Low-confidence input leads to a repeat or confirmation request. |
| REL-03 | Silence gets a gentle prompt after N seconds and an auto-pause with a checkpoint after M seconds, both configurable. |
| REL-04 | Barge-in stops playback immediately. In ASSESSMENT, an answer is accepted only after the question has been fully delivered. |
| REL-05 | Provider 429 errors and timeouts trigger backoff with jitter and a visible status. Repeated failures offer text mode. A reply is never fabricated. |
| REL-06 | If the sideband drops, reconnect by `call_id` with backoff. If it can't recover within T seconds, end the call gracefully and offer to resume from the checkpoint. |
| REL-07 | If WebRTC fails or disconnects, create a new call and restore from the latest checkpoint. Grades are never duplicated, because attempts are idempotent. |

---

## 11. Safety, privacy and compliance

| ID | Requirement |
|---|---|
| SAFE-01 | Use synthetic profiles only. The app refuses to create non-synthetic child profiles until a documented compliance sign-off flag exists (out of scope). Write `docs/compliance.md` as a checklist covering India's DPDP Act 2023 (verifiable parental consent, no tracking or targeted ads for children, purpose limitation) **[VERIFY]**. It is a checklist, not a legal claim. |
| SAFE-02 | Raw audio is off by default. Transcripts are retained for `TRANSCRIPT_RETENTION_DAYS` and purged by a worker job, which is tested. |
| SAFE-03 | Guardian-initiated deletion of a child's data is a hard delete across tables and caches, with an audit record that holds no personal data. |
| SAFE-04 | Safety checks that don't rely on a model are mandatory: tool authorization, input length limits, PII redaction before logging, rate limits, a session time cap and an allow-list of tools for each session purpose. Model-based moderation can be added as an extra layer but never replaces these. |
| SAFE-05 | Tutor instructions keep the tutor on curriculum topics, age-appropriate and free of external links. Off-topic or unsafe requests get a fixed authored deflection. |

---

## 12. Observability, quality, latency and cost

| ID | Requirement |
|---|---|
| OBS-01 | Record each voice session's time to first audio, turn latency (end of speech to first audio), tool round-trip time, reconnect count and token or usage counts from provider usage events **[VERIFY fields]**. |
| OBS-02 | Cost = usage × prices from `config/pricing.yaml`. That file holds a `source_url` and `retrieved_at` and is filled from the provider's pricing page **[VERIFY]**. Never hardcode prices in code. |
| OBS-03 | Quality evaluation sets live under `evals/`: a fraction/number parser table, Hinglish code-switch utterances, the English grammar grader set and the science retrieval set. Report accuracy per set in each phase's metrics. |
| OBS-04 | Audio fixtures are synthetic TTS output (Indian English and Hindi voices, with the licence recorded) or adult tester recordings with written consent. Each has a provenance manifest. No children's voices are used. |

---

## 13. Deployment (Docker Compose)

| ID | Requirement |
|---|---|
| DEP-01 | The compose services are `db` (Postgres with pgvector), `redis`, `migrate` (one-shot migrations and idempotent seed), `api`, `worker` and `web`. Every long-running service has a healthcheck, and `depends_on` uses conditions. |
| DEP-02 | `docker compose up --build` from a clean clone gives a working app at http://localhost:3000, with no `.env` file needed (see CLAUDE.md §3). |
| DEP-03 | Without `OPENAI_API_KEY`, voice, the rubric grader and embeddings are explicitly disabled with a stated reason, and everything else works. |
| DEP-04 | In `APP_ENV=production`, startup refuses default secrets, `allow_drafts`, and demo seed data without explicit `PUBLIC_DEMO_ACCESS=true` (ADR-0013). |
| DEP-05 | GitHub Actions runs lint, typecheck, unit and integration tests, Playwright against `docker compose up`, and a secret scan. |
| DEP-06 | The README covers the one-command quickstart, demo credentials, the full environment variable table, an architecture diagram (Mermaid), the test commands, known limitations and the blockers. |

### 13.1 Environment variables (starting list; Claude Code keeps README and `.env.example` in sync)

| Variable | Service(s) | Required | Default | Purpose |
|---|---|---|---|---|
| `OPENAI_API_KEY` | api, worker | For voice, rubric grading and embeddings only | *(empty)* | Server-side provider key. Never sent to the browser. |
| `OPENAI_BASE_URL` | api, worker | No | `https://api.openai.com/v1` | Provider base URL |
| `OPENAI_REALTIME_MODEL` | api, worker | No | Set in Phase 0 from docs **[VERIFY]** | Realtime speech model ID |
| `OPENAI_REALTIME_VOICE` | api | No | Set in Phase 0 **[VERIFY]** | Output voice |
| `OPENAI_TRANSCRIBE_MODEL` | api | No | Set in Phase 0 **[VERIFY]** | Input transcription model used for grading |
| `OPENAI_GRADER_MODEL` | api, worker | No | Set in Phase 0 **[VERIFY]** | Rubric grader (structured output) |
| `OPENAI_EMBEDDING_MODEL` | worker | No | Set in Phase 0 **[VERIFY]** | Content embeddings for pgvector |
| `APP_ENV` | all | No | `development` | `development` or `production` |
| `SECRET_KEY` | api | In production | Dev-only default | JWT and CSRF signing |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | db, api, worker, migrate | No | `bologuru` / `bologuru` / `bologuru` | Database credentials |
| `DATABASE_URL` | api, worker, migrate | No | Built from the above | SQLAlchemy URL |
| `REDIS_URL` | api, worker | No | `redis://redis:6379/0` | Redis |
| `APP_TIMEZONE` | api, worker | No | `Asia/Kolkata` | Default profile timezone |
| `CONTENT_SERVE_MODE` | api | No | `allow_drafts` (development) | `allow_drafts` or `approved_only` |
| `SEED_DEMO_DATA` | migrate | No | `true` | Seed synthetic demo accounts |
| `PUBLIC_DEMO_ACCESS` | api, worker, migrate | No | `false` | Explicit production demo opt-in; shared staff are read-only (ADR-0013) |
| `DEMO_PASSWORD` | migrate | No | Documented dev value | Password for the seeded demo accounts |
| `STORE_RAW_AUDIO` | api, worker | No | `false` | Raw audio retention (off) |
| `TRANSCRIPT_RETENTION_DAYS` | worker | No | `30` | Transcript purge window |
| `VOICE_MAX_SESSION_MINUTES` | api | No | `20` | Session cap |
| `WEB_PORT` / `API_PORT` | web, api | No | `3000` / `8000` | Host ports |
| `LOG_LEVEL` | all | No | `info` | Logging level |

---

## 14. Glossary

- **Completion:** content was covered. It is not evidence of learning.
- **Mastery:** verified evidence under ENG-04.
- **Sideband:** the server-side WebSocket attached to a live WebRTC call, used for control and tools.
- **Transfer problem:** a new item that applies the same objective in an unfamiliar context.
- **Language pack:** the versioned locale bundle described in LANG-02.
