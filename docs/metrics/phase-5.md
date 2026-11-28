# Phase 5 metrics: robustness

Measured 2026-11-28 on the development host: macOS arm64, Docker Engine 29.5.2, Compose v5.1.3. **No `OPENAI_API_KEY` was available.** Rows marked *fake* are measured against the test-only fake Realtime server or a test double of the provider HTTP API. Rows that need real audio or the real provider are "not measured: no key".

## Robustness table

Duplicate grades must be 0 in every row.

| Condition | What happens | What the child sees | Checkpoint kept | Duplicate grades | Evidence (test) |
|---|---|---|---|---|---|
| Mic permission denied (REL-01) | Voice never starts | "Microphone permission was denied. You can keep learning in text mode." Text lesson works | n/a | n/a | E2E `phase5.spec.ts` `@fault` mic denied |
| Insecure page (REL-01) | Voice never starts | "Voice needs a secure (https or localhost) page…" | n/a | n/a | E2E `phase5.spec.ts` insecure page; vitest REL-01 |
| No microphone (REL-01) | Voice never starts | "No microphone was found…" | n/a | n/a | `web/lib/voice.ts` (`NotFoundError`); not driven by a test (Chromium's fake device always exists) |
| Provider 429 with `Retry-After` (REL-05) | Waits at least `Retry-After` plus jitter, then retries | Connecting | n/a | 0 | `test_retry.py` (*fake*) |
| Provider 429 without `Retry-After` | Exponential backoff with jitter (3 retries) | Connecting | n/a | 0 | `test_retry.py` (*fake*) |
| Provider still busy after the retries | Lesson stopped with a checkpoint | "Voice is busy right now… or use text mode." | yes | 0 | `test_retry.py::test_child_sees_an_honest_reason…` (*fake*) |
| Quota, billing or spend 429 | **Not** retried | "Voice is unavailable right now (provider account limit). Please use text mode." | yes | 0 | `test_retry.py` (*fake*) |
| Timeout or network error on call create | Retried | Connecting | n/a | 0 | `test_retry.py` (*fake*) |
| Rubric grader 503, then OK | Retried, then graded | normal | yes | 0 | `test_retry.py` (*fake*) |
| Rubric grader persistently failing | Saved **ungraded** with the reason, never fabricated | "saved, not checked" | yes | 0 | `test_retry.py` (*fake*) |
| Sideband drop, re-attach within T (REL-06) | Re-attached by `call_id`, lesson continues, `reconnects = 1` | "Reconnecting voice…" then "Voice reconnected." | yes | **0** (replayed transcript and tool call graded once) | `test_faults.py::test_drop_then_reattach…` (*fake*) |
| Sideband drop, no re-attach in T | Hangup; `Stop(error)` checkpoint at the same position | "Voice connection lost. Your place is saved…" | yes (resumable) | 0 | `test_faults.py::test_drop_without_reattach…` (*fake*) |
| WebRTC failure (REL-07) | One automatic new call with `resume=true` | "Reconnecting voice…"; on a second failure, "Try voice again, or keep going in text mode." | yes | **0** (new call starts from the checkpoint, no re-grade) | `test_faults.py::test_new_call_after_webrtc_failure…` (*fake*); browser auto re-call not driven live |
| Silence for N s (REL-03) | One gentle authored prompt | the tutor's prompt | n/a | 0 | `test_robustness.py::test_silence_prompt…` (*fake*, N=1 s) |
| Silence for M s (REL-03) | Auto-pause with a checkpoint; the mic is muted | "Paused because it was quiet…" | yes | 0 | same test (*fake*, M=2 s) |
| Low-confidence transcript (REL-02) | Not graded; the child is asked to repeat | "Sorry, I couldn't hear that clearly…" | yes | 0 (no attempt written) | `test_robustness.py::test_low_confidence…` (*fake*) |
| Barge-in while a test question is read (REL-04) | The answer is rejected until the question is read in full | the tutor re-reads the question | yes | 0 | `test_robustness.py::test_test_answer_counts_only_after…` (*fake*) |
| Push-to-talk toggle (UX-03) | `session.update` turns turn detection off, then back to server VAD | Hold to talk | n/a | n/a | `test_robustness.py::test_push_to_talk…` (*fake*) |
| "Hindi mein samjhao" (SCN-LANG-01) | Same block, question and state in hi-IN | the same question in Hindi | yes | 0 | `test_language.py`, E2E `phase5.spec.ts` (text and voice transcript paths) |
| "Marathi mein" / Spanish (SCN-LANG-02) | Authored limitation plus an offer; nothing changes | "I can't teach in Marathi yet. Shall we continue in Hindi or English?" | yes | 0 | `test_language.py`, E2E |
| Transcription reports `languages: ["hi"]` (LANG-04) | Ignored: locale unchanged | — | yes | 0 | `test_language.py::test_lang_04…` (*fake*) |
| Hinglish choice "pehla wala" (LANG-01) | First option chosen | graded normally | yes | 0 | `test_language.py::test_hinglish_choice…` |

## Audio suite (REL-02, OBS-04)
`scripts/mix_audio.py` mixes 8 task clips under 9 conditions:
- clean
- white noise at 20, 10, 5 and 0 dB SNR
- pink noise at 10 dB
- echo (180 ms, 0.5 gain)
- background speech ("babble") at 10 and 5 dB

The mixing math is verified keyless (`test_mix_audio.py`: SNR within 0.05 dB).

| Condition | Task success rate |
|---|---|
| clean, white 20/10/5/0 dB, pink 10 dB, echo, babble 10/5 dB | **not measured: no key** (needs `make audio-fixtures audio-mix test-live`, `test_live_audio_suite.py`) |

The Hinglish, Indian-accent and ambiguous-number fixtures are in the suite: `nau_gyarah` (confirm), `aadha`, and `yesterday_i_go` in three accents (Phase 4).

## Not measured (no key)
- whether re-attaching the sideband by `call_id` works against the real provider (research H3)
- real 429 behaviour of `/v1/realtime/calls` (H5)
- the logprob threshold calibration (`LOW_CONFIDENCE_LOGPROB = -1.0` is a starting value)
- barge-in timing
- push-to-talk audio
- task success per noise condition
