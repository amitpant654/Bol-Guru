# ADR-0009: Language switching, audio robustness and failure recovery

- Status: accepted (Phase 5). These are defaults chosen in the approved plan (2026-11-28); the owner may change the numbers through env vars.
- Spec: LANG-01, LANG-03, LANG-04, SCN-LANG-01/02, REL-01..07, UX-03
- Evidence: docs/research/openai-realtime.md §C, §D, §G, §K

## Decisions

1. **Language requests.**
   - Explicit phrases ("Hindi mein samjhao", "in English", "मराठी में", "en español") live in the supported packs (`phrases.language_requests`).
   - A supported target triggers `SetLocale`: same block, question and state.
   - A planned target (mr-IN, es) gets that pack's authored `limitation_message` and an offer of Hindi or English, with no state change.
   - The transcription model's detected `languages` field is never used (LANG-04).
2. **Hinglish multiple choice.** Option ordinals ("pehla", "doosra", "first", "option one") count as choices, through `phrases.option_ordinals`.
3. **Low confidence (REL-02).**
   - **Logprobs:** transcription logprobs are requested in the session config. A mean token logprob below `LOW_CONFIDENCE_LOGPROB` (a calibrated constant) means the answer is not graded; the child is asked to repeat.
   - **Parser ambiguity:** handled as before (`needs_confirmation`).
4. **Silence (REL-03).**
   - At `VOICE_SILENCE_PROMPT_SECONDS` (15) without speech since the tutor finished: one authored gentle prompt.
   - At `VOICE_SILENCE_PAUSE_SECONDS` (45): `Pause` with a checkpoint. The browser mutes the mic and shows Paused.
5. **Barge-in (REL-04).**
   - Server VAD truncates playback (`interrupt_response: true`).
   - In ASSESSMENT, an answer to a question whose reading was cut short is rejected (`response.done` with status `cancelled`/`incomplete` and reason `turn_detected`), and the question is read again.
6. **Push-to-talk (UX-03).**
   - **Toggle:** sends `/control ptt_on|ptt_off`, then the worker sends `session.update` with `turn_detection` set to `null` or back to `server_vad`.
   - **Press and release:** the browser sends the documented WebRTC buffer events. Press: `input_audio_buffer.clear`, plus `response.cancel` and `output_audio_buffer.clear` if the tutor is speaking. Release: `input_audio_buffer.commit` and `response.create`.
7. **Provider errors (REL-05).**
   - **Retried:** 429 `slow_down`, 503, timeouts and network errors. Up to 3 retries, waiting at least `Retry-After` plus jitter, otherwise exponential backoff with jitter.
   - **Never retried:** the quota, billing and spend codes.
   - **When it gives up:** voice reports `voice_busy` with a text-mode offer, and graders and embeddings leave answers ungraded. Nothing is fabricated.
8. **Sideband drop (REL-06).**
   - The worker reconnects by `call_id` with backoff and jitter for up to `VOICE_SIDEBAND_RECOVERY_SECONDS` (20), keeping its lease.
   - If it fails: hangup, `Stop(error)` with a checkpoint, and `voice_status: lost`, with Resume or Text mode offered.
   - Re-attach is undocumented (H3), so this path must be proven in the live run. The end-and-resume path is always tested.
9. **WebRTC failure (REL-07).**
   - The browser automatically starts one new call with `resume=true` (checkpoint restore), then offers *Try voice again* or *Text mode*.
   - Grades are never duplicated: attempt keys and provider `call_id` deduplication hold across calls and reconnects.
10. **Honest status.**
    - The worker publishes `voice_status` envelopes (`reconnecting`, `restored`, `lost`, `busy`, `silence_paused`) on the lesson's SSE channel. They never change `seq` or the engine state.
