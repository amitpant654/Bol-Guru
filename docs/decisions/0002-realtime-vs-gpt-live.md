# ADR-0002: Realtime API vs GPT-Live

- Status: accepted. **Realtime stays the default**, per SPEC VOICE-09. The question is reopened for the owner below.
- Date: 2026-11-27
- Evidence: [docs/research/openai-realtime.md](../research/openai-realtime.md) §A–F, official OpenAI docs accessed 2026-11-27

## Context
VOICE-09 requires the OpenAI Realtime API: WebRTC through `POST /v1/realtime/calls`, plus a sideband WebSocket attached by `call_id`. Moving to the separate **GPT-Live** API (`/v1/live/sessions`) needs an ADR and the owner's approval. Phase 0 research confirmed that both APIs exist and are GA.

## How they differ (details in the research doc)
| | Realtime (`/v1/realtime/calls`) | GPT-Live (`/v1/live/sessions`) |
|---|---|---|
| Create | multipart: `sdp` plus a `session` JSON part. Returns 201 with the SDP answer, and `call_id` comes from `Location`. | JSON `{session, transport:{type:"webrtc", sdp}}`. Returns 201 with `{session:{id}, transport:{sdp}}`. |
| Sideband | `wss://api.openai.com/v1/realtime?call_id=…`. Re-attach and event replay are **not documented**. | `wss://…/v1/live/sessions/{id}/attach`, which replays the last 3 seconds of events |
| Tools | The voice model emits function calls. We reply with `function_call_output` and then `response.create`. | **Delegation.** A Responses-API model or our backend handles tools, not the voice model. |
| Turn control | `turn_detection` (server or semantic VAD), or `null` plus a manual `input_audio_buffer.commit` for push-to-talk | The model decides when to speak. **No manual commit**, and no event that marks the end of each spoken response. |
| Playback end | `output_audio_buffer.stopped` (WebRTC) | No per-response end event |
| Max session | 60 minutes | 2 hours connected |
| Models | `gpt-realtime-2.1`, `gpt-realtime-2.1-mini` | `gpt-live-1`, `gpt-live-1.1` |
| Pricing | Per token (see `config/pricing.yaml`) | $0.05 per active minute and $0.02 per standby minute, plus backend model usage |
| Hindi voice | None documented. `marin` and `cedar` are the recommended voices; Hindi quality is unverified. | `nira` (Hindi) |
| Deprecation | None for the API. Older realtime *models* are deprecated. | n/a (new) |

## Decision
Keep the Realtime API, as VOICE-09 specifies. No blocker was found:
- The endpoint, the sideband, the tool-call loop and the push-to-talk mechanism are all documented.
- The spec depends on Realtime-only mechanics:
  - Manual commit for push-to-talk (UX-03)
  - "Question fully delivered" detection through `output_audio_buffer.stopped` (REL-04)
  - Voice-model tool calls validated on the sideband (VOICE-06)
  - Provider input transcripts for grading (VOICE-08)

## Consequences and risks to watch
- OpenAI's audio guide now says to "start with GPT-Live" for new conversational voice apps. Realtime could be deprecated within this project's lifetime. Keep provider-specific event handling behind one adapter in the worker, so a later migration stays contained.
- GPT-Live has a dedicated Hindi voice and Realtime does not. A listening test of `marin` and `cedar` for Hindi and Hinglish is needed in Phase 2 (research blocker H8).
- Sideband recovery for REL-06 isn't documented for Realtime (research blocker H3). Phase 2 must test it live. If re-attach by `call_id` turns out to be impossible, that's a reason to revisit this ADR.

## Question for the owner
Do you want a GPT-Live spike, time-boxed and in its own branch, before Phase 2 commits to Realtime? It would mainly test the Hindi voice and sideband replay. Until you answer, Realtime stays the default.
