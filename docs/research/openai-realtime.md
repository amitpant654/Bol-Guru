# OpenAI Realtime API: verified facts for BoloGuru

Status: research for Phase 0. Every source was **accessed 2026-11-27**.
Scope: OpenAI first-party sources only. When a fact could not be verified, it is marked **UNVERIFIED** and listed in section H.

## Sources

Every source below was accessed on 2026-11-27. I fetched the docs pages as their Markdown exports by appending `.md` to the URL. That is OpenAI's own documented mechanism, stated in the `llms.txt` header on every page. Links under `platform.openai.com/docs/...` return 301 redirects to `developers.openai.com/api/docs/...` (checked for `/docs/guides/realtime-webrtc` and `/docs/pricing`).

| ID | Source | Type |
|---|---|---|
| S1 | https://developers.openai.com/api/docs/guides/voice-webrtc (Realtime section, `?api=realtime`; `/guides/realtime-webrtc` serves the same 50,768-byte Markdown) | Docs guide |
| S2 | https://developers.openai.com/api/docs/guides/voice-server-controls (Realtime section `?api=realtime`; GPT-Live section `?api=live`) | Docs guide |
| S3 | https://developers.openai.com/api/reference/resources/realtime/subresources/calls/methods/create | API reference |
| S4 | https://developers.openai.com/api/reference/resources/realtime/subresources/calls (accept, hangup, refer and reject) | API reference |
| S5 | https://github.com/openai/openai-openapi/blob/abe304d1e5f1264fd3a11499ab57c0d17f5c1df3/openapi.yaml (commit of 2026-11-25; paths `/realtime/calls*`, `/realtime/client_secrets`, `/live/sessions*`) | OpenAPI spec |
| S6 | https://developers.openai.com/api/docs/guides/realtime-conversations | Docs guide |
| S7 | https://developers.openai.com/api/reference/resources/realtime/client-events | API reference |
| S8 | https://developers.openai.com/api/reference/resources/realtime/server-events | API reference |
| S9 | https://developers.openai.com/api/docs/guides/realtime-vad | Docs guide |
| S10 | https://developers.openai.com/api/docs/guides/realtime (beta-to-GA migration and safety identifiers) | Docs guide |
| S11 | https://developers.openai.com/api/docs/guides/realtime-transcription | Docs guide |
| S12 | https://developers.openai.com/api/docs/guides/transcription | Docs guide |
| S13 | https://developers.openai.com/api/docs/guides/voice-latency-cost (`?api=realtime`) | Docs guide |
| S14 | https://developers.openai.com/api/docs/models and https://developers.openai.com/api/docs/models/all | Model catalog |
| S15 | `https://developers.openai.com/api/docs/models/<id>` for `gpt-realtime-2.1`, `gpt-realtime-2.1-mini`, `gpt-transcribe`, `gpt-live-transcribe`, `gpt-realtime-whisper`, `gpt-6-luna`, `gpt-5.6-luna`, `text-embedding-3-small`, `text-embedding-3-large`, `gpt-live-1.1` | Model pages |
| S16 | https://developers.openai.com/api/docs/deprecations | Docs |
| S17 | https://developers.openai.com/api/docs/changelog | Docs |
| S18 | https://developers.openai.com/api/docs/pricing (cross-checked against https://openai.com/api/pricing, which redirects to https://openai.com/business/pricing/#api) | Pricing pages |
| S19 | https://developers.openai.com/api/docs/guides/live, `/guides/live-migration`, `/guides/live-conversations`, `/guides/live-delegation`, `/guides/audio`, `/guides/voice-agents` | Docs guides |
| S20 | https://developers.openai.com/api/reference/resources/live/sideband-websocket and `/live/primary-websocket` | API reference |
| S21 | https://developers.openai.com/api/docs/guides/rate-limits and https://developers.openai.com/api/docs/guides/error-codes | Docs guides |
| S22 | openai-python at commit `f2b2399c8615bcc667660b5a014b8f34792e37c5` (main, 2026-11-26; latest release v3.60.0, 2026-11-26): `src/openai/types/realtime/audio_transcription.py`, `src/openai/resources/realtime/realtime.py`, `src/openai/resources/realtime/calls.py`, `src/openai/_websocket_connection.py` | SDK source |
| S23 | https://developers.openai.com/api/docs/guides/speech-to-text ("Supported languages") | Docs guide |
| S24 | https://developers.openai.com/api/docs/guides/embeddings | Docs guide |

---

## A. WebRTC server-side flow ("unified interface"): `POST /v1/realtime/calls`

**Flow** [S1]:
1. The browser creates an `RTCPeerConnection`, adds the microphone track and creates the data channel `"oai-events"`. It then creates the SDP offer and POSTs it to our server as the raw body with `Content-Type: application/sdp`.
2. Our server "combines that SDP with its session configuration in a multipart form" and sends it to `https://api.openai.com/v1/realtime/calls`, authenticated with the **standard API key**.
3. Our server returns the SDP answer text to the browser, which calls `setRemoteDescription({type: "answer", sdp})`.

**Request** [S3, S5]:
- `POST https://api.openai.com/v1/realtime/calls`
- Body content type `multipart/form-data` with these fields:
  - `sdp` (string, **required**): the WebRTC SDP offer. The OpenAPI encoding gives the part content type as `application/sdp` [S5].
  - `session` (optional `RealtimeSessionCreateRequest`): a JSON session config whose part content type is `application/json` [S5]. Inside it, `type: "realtime"` is required ("Always `realtime` for the Realtime API") [S3].
- Official curl example [S3, S5]:
  ```
  curl -X POST https://api.openai.com/v1/realtime/calls \
    -H "Authorization: Bearer $OPENAI_API_KEY" \
    -F "sdp=<offer.sdp;type=application/sdp" \
    -F 'session={"type":"realtime","model":"gpt-realtime-2.1"};type=application/json'
  ```
- The Node example in the guide builds `FormData` with `fd.set("sdp", sdp)` and `fd.set("session", JSON.stringify({type:"realtime", model:"gpt-realtime-2.1", audio:{output:{voice:"marin"}}}))` [S1].
- openai-python `client.realtime.calls.create(sdp=..., session=...)` sends multipart with parts `{"sdp": "application/sdp", "session": "application/json"}` and the header `Accept: application/sdp` [S22, `resources/realtime/calls.py`].
- A second documented variant takes a raw body with `Content-Type: application/sdp`. It is used **only** with an ephemeral client secret, and the session params then come from the token [S3, S5].

**Headers** [S1, S3, S10]:
- `Authorization: Bearer <standard API key>` (required, server-side only).
- `OpenAI-Safety-Identifier: <stable hashed user id, ≤128 chars>` (optional and recommended). It must be set by the trusted backend [S1, S10].
- `OpenAI-Beta`: **must not be sent**. The guide says "Remove the `OpenAI-Beta: realtime=v1` header when calling the GA interface" [S10]. The beta interface was "deprecated and removed from the API on May 12, 2026" [S17, entry of May 12, 2026; S16 lists `OpenAI-Beta: realtime=v1` with shutdown May 12, 2026].

**Response** [S5, `/realtime/calls` → `responses."201"`]:
- Status **`201 Created`**: "Returns `201 Created` with the SDP answer in the response body."
- Body content type `application/sdp` ("SDP answer produced by OpenAI for the peer connection").
- **`Location` header**: "Relative URL containing the call ID for subsequent control requests." The documented example is `Location: /v1/realtime/calls/rtc_123456`, and a sample call ID looks like `rtc_u1_9c6574da8b8a41a18da9308f4ad974ce` [S2].
- **Deriving `call_id`**: take the last path segment of `Location`. The documented code is `location?.split("/").pop()` [S2]. The hangup reference confirms "For WebRTC sessions, reuse the call ID returned in the `Location` header" [S4].
- The guide's example proxy forwards `Location` to the browser. In BoloGuru the backend keeps it and must not need to forward it [S1].
- Error statuses for this endpoint are **not documented**: the spec lists only `201` (see section H).

**Alternative: ephemeral client secrets** (note only) [S1, S5]: `POST https://api.openai.com/v1/realtime/client_secrets` with the standard key and a JSON body `{session: {...}}` returns a short-lived secret (`ek_...`, read from `value`) with a configurable TTL. The browser then POSTs raw `application/sdp` to `/v1/realtime/calls` with `Authorization: Bearer <ephemeral key>`. With this flow the browser talks to OpenAI directly. SPEC VOICE-02 uses the unified interface instead.

## B. Sideband WebSocket and call control

**URL and auth** [S2, Realtime section]:
- `wss://api.openai.com/v1/realtime?call_id=<call_id>`, for example `wss://api.openai.com/v1/realtime?call_id=rtc_xxxxx`.
- Header `Authorization: Bearer <OPENAI_API_KEY>`. The key must belong to "the project that owns the active call".
- openai-python: `client.realtime.connect(call_id=...)` adds `call_id` to the query. Its docstring says: "To join an existing call, set `call_id` instead" of `model` [S22, `resources/realtime/realtime.py`].
- The safety identifier header applies to WebSocket connections from a trusted server too [S10].
- What it does: "two active connections to the same Realtime session". The server connection can "monitor the session, update instructions, and respond to tool calls" with the same events as a normal Realtime WebSocket [S2]. The doc example sends `{"type":"session.update","session":{"type":"realtime","instructions":"..."}}` [S2].

**Lifetime and limits:**
- "The maximum duration of a Realtime session is **60 minutes**." [S6, "Session lifecycle events"]
- SIP only: "The WebSocket connection will live for the life of the SIP call." [S2] No equivalent statement exists for WebRTC.
- What happens when the sideband disconnects, whether the call continues without one, whether re-attaching by `call_id` is supported and whether missed events are replayed: **UNVERIFIED** for Realtime. The Realtime docs don't cover it. The GPT-Live sideband *does* document a 3-second replay (section F), but that is a different API.
- openai-python 3.60.0 has generic client-side WebSocket auto-reconnect (`on_reconnecting`, `max_retries=5`, `initial_delay=0.5`, `max_delay=8.0`, reconnect only on "recoverable" close codes) [S22, `resources/realtime/realtime.py`, `_websocket_connection.py`]. That is SDK behaviour, not a server guarantee.

**Call control endpoints** [S4, S5]. All use `Authorization: Bearer $OPENAI_API_KEY`:

| Endpoint | Applies to | Body | Documented response |
|---|---|---|---|
| `POST /v1/realtime/calls/{call_id}/hangup` | SIP **and WebRTC** ("End an active Realtime API call, whether it was initiated over SIP or WebRTC") | none | `200` "when OpenAI begins terminating the realtime call"; `404` not found |
| `POST /v1/realtime/calls/{call_id}/accept` | SIP incoming (`realtime.call.incoming` webhook) | JSON session config (`type: "realtime"`, ...) | `200`; `404`; `409`; `500` (plain text) |
| `POST /v1/realtime/calls/{call_id}/reject` | SIP incoming | `{"status_code": <SIP code>}`, default `603` | (see S5) |
| `POST /v1/realtime/calls/{call_id}/refer` | SIP | `{"target_uri": "tel:+1..." \| "sip:..."}` | (see S5) |

For BoloGuru, `hangup` is the only one that applies (the session time cap in SAFE-04, and admin kill).

## C. Event names and fields (GA interface)

Field names below are quoted from S7 (client events) and S8 (server events) unless marked otherwise.

**Client events** (complete list in S7): `session.update`, `input_audio_buffer.append`, `input_audio_buffer.commit`, `input_audio_buffer.clear`, `conversation.item.create`, `conversation.item.retrieve`, `conversation.item.truncate`, `conversation.item.delete`, `response.create`, `response.cancel`, `output_audio_buffer.clear`. Every client event accepts an optional `event_id`, which is echoed in errors.

**Server events** (complete list in S8): `error`, `session.created`, `session.updated`, `conversation.created`, `conversation.item.created`, `conversation.item.added`, `conversation.item.done`, `conversation.item.retrieved`, `conversation.item.input_audio_transcription.completed`, `conversation.item.input_audio_transcription.delta`, `conversation.item.input_audio_transcription.segment`, `conversation.item.input_audio_transcription.failed`, `conversation.item.truncated`, `conversation.item.deleted`, `input_audio_buffer.committed`, `input_audio_buffer.dtmf_event_received`, `input_audio_buffer.cleared`, `input_audio_buffer.speech_started`, `input_audio_buffer.speech_stopped`, `input_audio_buffer.timeout_triggered`, `output_audio_buffer.started`, `output_audio_buffer.stopped`, `output_audio_buffer.cleared`, `response.created`, `response.done`, `response.output_item.added`, `response.output_item.done`, `response.content_part.added`, `response.content_part.done`, `response.output_text.delta`, `response.output_text.done`, `response.output_audio_transcript.delta`, `response.output_audio_transcript.done`, `response.output_audio.delta`, `response.output_audio.done`, `response.function_call_arguments.delta`, `response.function_call_arguments.done`, `response.mcp_call_arguments.delta`, `response.mcp_call_arguments.done`, `response.mcp_call.in_progress`, `response.mcp_call.completed`, `response.mcp_call.failed`, `mcp_list_tools.in_progress`, `mcp_list_tools.completed`, `mcp_list_tools.failed`, `rate_limits.updated`.

**Session update** [S7]: `session.update` sets the config and the server answers with `session.updated` ("showing the full, effective configuration"). `session.created` arrives first when the session is ready [S6].
- "Only the fields that are present in the `session.update` are updated."
- To clear a field: pass `""` for `instructions`, `[]` for `tools` and `null` for `turn_detection`.
- `voice` and `model` can't be updated. `voice` can be changed only "if there have been no other audio outputs yet".

**Tool definitions** [S3, S6]. Set `session.tools` (or `tools` on `response.create` for a single response) to an array of:
```json
{"type": "function", "name": "...", "description": "...", "parameters": { JSON Schema }}
```
Related fields:
- `session.tool_choice`: `"none" | "auto" | "required"`, or `{"type":"function","name":"..."}`. Default `"auto"`.
- `parallel_tool_calls` (boolean): "Only supported by reasoning Realtime models such as `gpt-realtime-2`."

**How the model emits a function call** [S6, S8]:
- `response.function_call_arguments.delta` streams: `call_id`, `delta`, `event_id`, `item_id`, `output_index`, `response_id`.
- `response.function_call_arguments.done` carries: `arguments` (a JSON string), `call_id`, `event_id`, `item_id`, `name`, `output_index`, `response_id`. It is "also emitted when a Response is interrupted, incomplete, or cancelled".
- `response.output_item.done` carries an `item` of type `function_call` with `arguments`, `name` and `call_id`. The GPT-Live migration guide names this as the Realtime event to "receive the completed function call" [S19 live-migration].
- `response.done`: `response.output[]` contains `{"type":"function_call","name":...,"call_id":...,"arguments":"{...}"}` [S6].

**Returning tool output** [S6, S7], followed by `{"type":"response.create"}` to make the model continue:
```json
{"type":"conversation.item.create","item":{"type":"function_call_output","call_id":"call_...","output":"<string>"}}
```
`output` is a free-text string; the guide uses a JSON string.

**Triggering a response**: `response.create`. It can override `instructions` and `tools` for that response only. Setting `conversation: "none"` makes an out-of-band response [S7].

**Input transcription** [S8]:
- `conversation.item.input_audio_transcription.delta`: `event_id`, `item_id`, `type`, `content_index`, `delta`, `logprobs`.
- `conversation.item.input_audio_transcription.completed`: `content_index`, `event_id`, `item_id`, `transcript`, `type`, `usage`, `languages` and `logprobs`.
  - `usage` takes one of two shapes: `{type:"tokens", input_tokens, output_tokens, total_tokens, input_token_details:{audio_tokens, text_tokens}}` or `{type:"duration", seconds}`.
  - `languages` is "Returned by `gpt-transcribe`".
  - The event "may come before or after the Response events". The transcript "may diverge somewhat from the model's interpretation, and should be treated as a rough guide."
- `conversation.item.input_audio_transcription.failed`: `content_index`, `error {code, message, param, type}`, `event_id`, `item_id`, `type`. Example `error.type` `"transcription_error"`, `code` `"audio_unintelligible"`.
- `conversation.item.input_audio_transcription.segment` (diarized segments): `id`, `content_index`, `start`, `end`, `speaker`, `text`, `item_id`.

**Output audio transcript** [S8]:
- `response.output_audio_transcript.delta`: `content_index`, `delta`, `event_id`, `item_id`, `output_index`, `response_id`.
- `response.output_audio_transcript.done`: the same fields plus `transcript`. It is also emitted when a response is interrupted.

**Speech started and stopped** [S8]:
- `input_audio_buffer.speech_started`: `audio_start_ms`, `event_id`, `item_id`.
- `input_audio_buffer.speech_stopped`: `audio_end_ms`, `event_id`, `item_id`.
- Related WebRTC/SIP-only events, each with `event_id` and `response_id`:
  - `output_audio_buffer.started`
  - `output_audio_buffer.stopped`: "completely drained on the server… emitted after… `response.done`". This is useful for REL-04, which accepts an answer only after the question has been fully delivered.
  - `output_audio_buffer.cleared`

**`response.done`** [S8, S13]:
- `response.status` is one of `completed | cancelled | failed | incomplete | in_progress`.
- `response.status_details.reason` is one of `turn_detected | client_cancelled | max_output_tokens | content_filter`. `status_details.error` holds `{code, message, type}`.
- `response.usage` (exact field names):
  - `input_tokens`, `output_tokens`, `total_tokens`
  - `input_token_details.audio_tokens`, `.text_tokens`, `.image_tokens`, `.cached_tokens`
  - `input_token_details.cached_tokens_details.audio_tokens`, `.text_tokens`, `.image_tokens`
  - `output_token_details.audio_tokens`, `.text_tokens`
- "Cached tokens here are counted as a subset of input tokens."
- Input transcription is billed separately; read its usage from `...input_audio_transcription.completed` [S13].
- Audio token rates: user audio is "1 token per 100 ms" and assistant audio "1 token per 50ms" [S13].

**`error`** [S8]:
```json
{"event_id": "...", "type": "error", "error": {"type": "invalid_request_error", "code": "...", "message": "...", "param": null, "event_id": "<client event_id that caused it>"}}
```
"Most errors are recoverable and the session will stay open."

**`rate_limits.updated`** [S8]: `{event_id, type, rate_limits: [{name: "requests"|"tokens", limit, remaining, reset_seconds}]}`. It is "Emitted at the beginning of a Response", and the tokens reserved for output are reflected in it.

## D. Session config (GA shape)

The `RealtimeSessionCreateRequest` fields [S3] are: `type: "realtime"` (required), `model`, `instructions`, `output_modalities` (`["audio"]` default or `["text"]`, not both), `audio.input{format, noise_reduction, transcription, turn_detection}`, `audio.output{format, speed (0.25–1.5), voice}`, `include` (`"item.input_audio_transcription.logprobs"`), `max_output_tokens` (1–4096 or `"inf"`), `parallel_tool_calls`, `prompt`, `reasoning.effort` (`minimal|low|medium|high|xhigh`, default `low`, "for reasoning-capable Realtime models such as `gpt-realtime-2`"), `tool_choice`, `tools`, `tracing`, `truncation` (`"auto"|"disabled"|{type:"retention_ratio", retention_ratio, token_limits.post_instructions}`).
The GA migration moves output audio config under `session.audio.output` and requires `session.type` [S10].

**Turn detection** (`session.audio.input.turn_detection`) [S3, S9]:
- `{"type":"server_vad", "threshold": 0.5, "prefix_padding_ms": 300, "silence_duration_ms": 500, "create_response": true, "interrupt_response": true, "idle_timeout_ms": null}`. These are the documented defaults. `idle_timeout_ms` accepts 5000–30000, is server_vad only and emits `input_audio_buffer.timeout_triggered`.
- `{"type":"semantic_vad", "eagerness": "low"|"medium"|"high"|"auto", "create_response": true, "interrupt_response": true}`. `auto` equals `medium`. The max timeouts for low, medium and high are 8s, 4s and 2s.
- `null` turns detection off, and "the client must manually trigger model response".
- When `create_response` and `interrupt_response` are both `false`, VAD events still fire and the backend creates the responses [S3, S6].

**Noise reduction** (`audio.input.noise_reduction`) [S3]: `{"type": "near_field" | "far_field", "strength": 0..1 (default 1)}`. Set it to `null` to turn it off. `near_field` is meant for headsets and `far_field` for laptop or room microphones.

**Input transcription** (`audio.input.transcription`) [S3, S22, `audio_transcription.py`]:
- `model`: one of `whisper-1`, `gpt-transcribe`, `gpt-live-transcribe`, `gpt-4o-mini-transcribe`, `gpt-4o-mini-transcribe-2025-12-15`, `gpt-4o-transcribe`, `gpt-4o-transcribe-diarize`, `gpt-realtime-whisper`. The SDK marks the whisper-1 and gpt-4o-* values as deprecated with shutdown 2027-02-26.
- `language` (ISO-639-1, single value).
- `languages` (array): "Supported by `gpt-transcribe` and `gpt-live-transcribe`". These models "use `languages` instead of the singular `language` field… Don't send both" [S11, S12].
- `prompt` (free text for gpt-4o-transcribe-family; not supported with `gpt-realtime-whisper`).
- `keywords` (array; gpt-transcribe and gpt-live-transcribe).
- `delay` (`minimal|low|medium|high|xhigh`): "Only supported with `gpt-realtime-whisper` in GA Realtime sessions".
- Transcription is off by default, and set to `null` to turn it off. It "runs asynchronously… should be treated as guidance of input audio content rather than precisely what the model heard" [S3].

**Push-to-talk over WebRTC** (documented procedure) [S6, "Push-to-talk › WebRTC and SIP"]:
1. Send `session.update` with `"turn_detection": null`.
2. On press, send `input_audio_buffer.clear`. If a response is in progress, send `response.cancel`. If playback is ongoing, send `output_audio_buffer.clear`, which "clear[s] out the unplayed audio, this truncates the conversation as well".
3. On release, send `input_audio_buffer.commit`. This also starts input transcription if it is enabled.
4. Send `response.create`.

**Barge-in**:
- With VAD on WebRTC, "the server will automatically truncate unplayed audio when there's a user interruption" [S6].
- `output_audio_buffer.clear` (WebRTC/SIP only) "should be preceded by a `response.cancel`" [S7].
- `conversation.item.truncate` is only needed for WebSocket audio [S6].

**Data channel**: label **`"oai-events"`**. Create it before `createOffer()` so it is in the SDP [S1].

## E. Model IDs and recommended defaults

| Env var | Recommended value | Evidence (all accessed 2026-11-27) |
|---|---|---|
| `OPENAI_REALTIME_MODEL` | **`gpt-realtime-2.1`** | Listed in the catalog [S14]. The model page says "Model ID: `gpt-realtime-2.1`", Realtime `v1/realtime`: Supported, function_calling [S15/gpt-realtime-2.1]. It is the model used in the `/v1/realtime/calls` examples [S1, S3, S5] and the named replacement for deprecated `gpt-realtime` [S16]. Released Jul 6, 2026 [S17]. |
| alt (cost) | `gpt-realtime-2.1-mini` | The model page calls it "distilled reasoning model for faster, lower-cost" and says Realtime: Supported [S15]. It is the replacement for deprecated `gpt-realtime-mini` [S16]. |
| `OPENAI_REALTIME_VOICE` | **`marin`** | Built-in voices are `alloy`, `ash`, `ballad`, `coral`, `echo`, `sage`, `shimmer`, `verse`, `marin`, `cedar`, and the docs say "We recommend `marin` and `cedar` for best quality" [S3, S6]. Default if unset: `alloy` [S3]. |
| `OPENAI_TRANSCRIBE_MODEL` | **`gpt-transcribe`** (needs a live test, see H1) | The Realtime cost guide says "Use `gpt-transcribe` for committed-turn transcription" for **input transcription in Realtime sessions** [S13]. The model page lists "committed turns in Realtime sessions" and gives multiple language hints and code-switching as features [S15/gpt-transcribe]. It is the named replacement for deprecated `whisper-1`/`gpt-4o-*-transcribe` [S16], and Active (not in the deprecated list) [S14]. Released Jul 28, 2026 [S17]. |
| alt | `gpt-live-transcribe` | The recommended model for *live captions* (`type:"transcription"` sessions) [S12]. Its model page lists Realtime `v1/realtime`: Not supported, `transcription_sessions`: Supported [S15], although it appears in the session enum [S3]. Not recommended here. |
| `OPENAI_GRADER_MODEL` | **`gpt-6-luna`** | The model page says "Our most efficient model for focused, high-volume tasks", lists `structured_outputs`, and gives Responses and Chat Completions as Supported [S15/gpt-6-luna]. It is listed under Flagship models [S14] and is the named replacement for deprecated `gpt-4o-mini`, `gpt-4.1-mini`, `gpt-5-nano` and `gpt-5.4-nano` [S16]. `reasoning.effort` supports `none`, `low`, `medium` (default), `high`, `xhigh` and `max` [S15]; consider `none`/`low` for latency. |
| `OPENAI_EMBEDDING_MODEL` | **`text-embedding-3-small`** | Active, with `v1/embeddings` Supported [S14, S15]. Default dimension `1536` (`3072` for `-large`) [S24]. `text-embedding-3-large` is "our most capable embedding model for both english and non-english tasks" [S15]; switch to it if the Hindi retrieval eval fails. The pgvector dimension is fixed, so decide before migrations. |

**Deprecated, so don't use them** [S16, S14]:
- `gpt-realtime` and `gpt-realtime-2025-08-28` (shutdown Jan 20, 2027)
- `gpt-realtime-mini` (Jan 20, 2027)
- `whisper-1`, `gpt-4o-transcribe`, `gpt-4o-mini-transcribe` and `gpt-4o-transcribe-diarize` (Feb 26, 2027)
- `gpt-4o-mini`, `gpt-4.1-mini` (Jan 14, 2027) and `gpt-5-nano` (Dec 11, 2026)

**Other current realtime IDs** [S3 enum, S14]:
- `gpt-realtime-2` and `gpt-realtime-1.5` (not in the deprecations list)
- `gpt-realtime-whisper` (live transcription, $0.017/min; "isn't the recommended starting model for a new transcription integration" [S12])
- `gpt-realtime-translate`

**Hindi and Indian-language notes**:
- Language hints: `languages` accepts "ISO 639-1 codes, such as `en`, `es`, and `fr`", and "The API rejects unsupported or incorrectly formatted language codes" [S11, S23]. `hi` is a valid ISO 639-1 *format*, but **no published supported-language list exists for `gpt-transcribe`/`gpt-live-transcribe`, so whether `hi` is accepted is UNVERIFIED** (H2).
- `gpt-transcribe` returns detected `languages` in `...completed` and "automatically uses earlier transcribed turns as context" in Realtime sessions [S11, S12].
- Realtime voices: none of the 10 Realtime voices is described as language-specific [S3]. Custom voices for Realtime "must be created from audio samples. Voices created from text prompts are supported only in Live" [S3]. GPT-Live has a Hindi voice, `nira` (feminine, natural), but it is **GPT-Live only** [S19 live-conversations; S17, Oct 16, 2026].

## F. GPT-Live (`/v1/live/sessions`): found and documented

The spec's statement is confirmed: GPT-Live is a separate, newer API with a different event contract.

- **Status**: "GPT-Live-1 is now generally available in the API" (Sep 10, 2026). `gpt-live-1.1` followed on Nov 19, 2026 [S17].
- **OpenAI's positioning**: "For a new conversational voice application, start with GPT-Live… Use the Realtime API when you need its session and tool model" [S19 audio].
- **Realtime deprecation**: **none** for the Realtime API or `/v1/realtime/calls`. The Deprecations page lists only older realtime *models* and the removed beta header [S16].
- **Endpoints** [S5]: `POST /v1/live/sessions`, `/v1/live/sessions/{session_id}/accept|fork|hangup|refer|reject`, `/v1/live/sessions/{session_id}/content`.
- **Create request** [S5, S1 live section]: `Content-Type: application/json`, `Authorization: Bearer $OPENAI_API_KEY`. The body is:
  ```
  {"session": {model, instructions, audio, delegation}, "transport": {"type": "webrtc", "sdp": "<offer>"}}
  ```
  `transport.type` can also be `"sip"`, with `destination` and `trunk`.
- **Create response** [S5]: `201` with `{"session":{"id":"live_123"},"transport":{"type":"webrtc","sdp":"<answer>"}}`. Documented error statuses: 400, 413, **429** ("could not start because a rate or quota limit was exceeded"), 500, 502, 503, 504.
- **Duration limit**: "Ringing is limited to 3 minutes and connected calls to 2 hours" [S5].
- **Transport** [S19 live]: WebRTC (recommended, data channel `"oai-events"`), WebSocket (primary) or SIP. Over WebRTC you wait for `session.started` and must **not** send `session.start` on the data channel [S1 live section].
- **Sideband** [S20 sideband, S2 live section]:
  - URL `wss://api.openai.com/v1/live/sessions/{session_id}/attach`, `Authorization: Bearer`.
  - "the sideband first replays events from the preceding 3 seconds"; deduplicate by `event_id`.
  - Close with `session.close` and wait for `session.closed`.
- **Event contract** (different from Realtime) [S20, S19 live-migration]:
  - Client events: `session.start`, `session.update`, `session.input_audio.append`, `session.input_audio.mute`/`unmute`, `session.instructions.append`, `session.commentary.append`, `session.thinking.append`, `session.output_audio.fixture.play`, `session.close`, `response.create`, `response.item.create`, `decision.create`, `decision.item.create`, `decision.item.delete`, and `transport.dtmf.send` (sideband).
  - Server events: `session.started`, `session.updated`, `session.paused`/`resumed`, `session.input_transcript.delta`, `session.output_transcript.delta`, `session.output_audio.delta`, `session.usage.updated`, `session.delegation.created`, `response.event`, `session.closed`, `error`, `info`, `transport.*` and `decision.*`.
  - Migration table: "GPT-Live decides when to speak; remove manual audio commits and voice-turn triggers", and "GPT-Live has no corresponding event marking the end of each spoken response."
- **Tool calling**: tools are handled by *delegation*, not by the voice model.
  - Responses delegation: `delegation.responses.{model, instructions, tools, tool_choice, parallel_tool_calls}`. Read the call from the `response.output_item.done` wrapped in `response.event`, return the result with `response.item.create`, then send `response.create`.
  - Client delegation: `session.delegation.created` carries metadata only, and our app runs the backend.
  - The delegation mode is fixed per session [S19 live-delegation, live-migration].
- **Models**: `gpt-live-1` and `gpt-live-1.1`, both on the Live endpoint only. `gpt-realtime-2.1` lists "Live `v1/live/sessions`: Not supported" [S15].
- **Pricing** [S18, S15/gpt-live-1.1]:
  - $0.05/min active and $0.02/min standby, billed per second. Backend model and tool usage is billed separately.
  - Creating a WebRTC session bills 15 s at init, credited later [S1 live section].
- **Context** [S19 live-conversations]: 128,000 tokens with automatic summarisation. Above 90% usage, a replacement engine starts with the original instructions plus ≤8,192 tokens of history.
- **Relevance to the SPEC (facts only, no decision)**:
  - No manual turn commit, which affects UX-03 push-to-talk and the ENG-02 ASSESSMENT gating.
  - Mic mute/unmute events exist.
  - Per VOICE-09, moving requires an ADR and approval.

## G. Rate limits and errors relevant to realtime

**Per-model limits** (default tiers) [S15]:

| Model | Build | Launch | Grow |
|---|---|---|---|
| `gpt-realtime-2.1` and `-mini` | 400 RPM / 200,000 TPM | 10,000 / 4,000,000 | 20,000 / 15,000,000 |
| `gpt-transcribe` | 5,000 RPM / 2,000,000 TPM | | |
| `gpt-6-luna` | 5,000 RPM / 2,000,000 TPM | | |

`gpt-live-1.1` has "separate concurrent-session limits", shown per organization [S15].
- In-session: the `rate_limits.updated` event (section C).
- HTTP [S21]:
  - `429` codes: `rate_limit_error`/`slow_down`, "Rate limit reached for requests", `credit_balance_exhausted`, `organization_spend_limit_exceeded`, `project_spend_limit_exceeded`, `organization_usage_limit_exceeded`.
  - `503` `service_unavailable_error`/`server_is_overloaded`.
  - "Follow `Retry-After` when it's present"; otherwise use exponential backoff with jitter and bounded attempts. Quota, billing and spend errors need user action, so don't retry them.
  - Headers: `x-ratelimit-limit-requests`, `x-ratelimit-remaining-requests`, `x-ratelimit-reset-requests`, plus the `-tokens` variants.
- `POST /v1/realtime/calls` error statuses (including whether 429 is returned) and Realtime concurrent-session limits are **not documented** (H5, H6).

## H. Unverified items and blockers

1. **H1 (blocker for VOICE-08):** It is unverified whether `gpt-transcribe` works as `audio.input.transcription.model` in a `type:"realtime"` session whose audio arrives over **WebRTC**. S13 recommends it for Realtime input transcription, but S11 says its committed-turn workflow "requires a WebSocket connection", and its model page says "Realtime sessions over WebSocket". **Needs a live test** (`@pytest.mark.live`). If it fails, try `gpt-live-transcribe`.
2. **H2 (blocker for LANG):** It is unverified whether `languages: ["hi","en"]` is accepted by `gpt-transcribe`/`gpt-live-transcribe`, because no supported-language list is published. Output script for Hindi and Hinglish speech (Devanagari or Latin) is also unknown. Needs a live test with representative audio.
3. **H3:** Realtime sideband disconnect behaviour is undocumented:
   - whether the WebRTC call survives with no sideband attached
   - whether re-attaching with the same `call_id` is allowed
   - whether events are replayed (only GPT-Live documents a 3 s replay)
4. **H4:** It is undocumented whether more than one sideband can attach to one `call_id` at once. This is relevant to the Redis single-owner lease, which should be kept.
5. **H5:** The error status codes and bodies for `POST /v1/realtime/calls` are undocumented; the spec lists only `201`. Treat non-2xx as failure, pass through the status, and log the body.
6. **H6:** Realtime concurrent-session limits are not documented. Only RPM and TPM are published.
7. **H7:** The 60-minute max session duration is documented, but no warning or close event before termination is documented.
8. **H8:** Hindi pronunciation quality of `marin`/`cedar` is unverified; it needs a listening test. No Hindi-specific Realtime voice exists.
9. **H9:** Choosing between `text-embedding-3-small` and `-large` for Hindi content needs an eval (OBS-03 science retrieval set). The docs only say that `-large` is stronger on non-English.

## I. Phase 2 re-verification (all accessed 2026-11-27)

Re-checked before Phase 2 coding, for every endpoint and event the Phase 2 code uses. The pages were fetched as `.md` exports again.

**Still current (no change):**
- **Changelog** [S17]: no entry dated 2026-11-20 or later touches Realtime, `/v1/realtime/calls`, realtime models, `gpt-transcribe` or the sideband. The only entries after Nov 20 (Nov 24) cover a chat-latest snapshot and healthcare model configurations.
- **WebRTC unified interface** [S1]:
  - data channel `oai-events`
  - the server sends multipart `sdp` + `session` to `https://api.openai.com/v1/realtime/calls` with the standard key (`fd.set("sdp", …); fd.set("session", sessionConfig)`)
- **Sideband** [S2]:
  - URL `"wss://api.openai.com/v1/realtime?call_id=" + callId` with `Authorization: Bearer`
  - `call_id = location?.split("/").pop()`
- **Calls create** [S3]: the body takes `sdp` and `session`, and `type` is "Always `realtime` for the Realtime API". The response example is an SDP body. Status `201` comes from the OpenAPI spec [S5], not this page.
- **Client events** [S7]: `session.update`, `conversation.item.create` (a `function_call_output` item with `call_id` and an `output` string), `response.create`, `response.cancel`, `output_audio_buffer.clear` (WebRTC/SIP only), `input_audio_buffer.commit` and `input_audio_buffer.clear`.
- **Server events** [S8], with the fields as in §C:
  - `response.function_call_arguments.done`
  - `conversation.item.input_audio_transcription.completed` / `.failed`
  - `input_audio_buffer.speech_started` / `speech_stopped`
  - `output_audio_buffer.started` / `stopped`
  - `response.done` (status and usage token details)
  - `response.output_audio_transcript.done`
  - `session.created` / `session.updated`
  - `error`
  - Doc inconsistency: the `speech_stopped` description mentions `min_silence_duration_ms`, while the session config uses `silence_duration_ms`. Phase 2 uses `silence_duration_ms` (the session schema).
- **Model** `gpt-realtime-2.1` [S15]: active, with no deprecation text.
- **Pricing** [S18]: `gpt-realtime-2.1` audio is $32.00 in, $64.00 out, $0.40 cached; text is $4.00 in, $24.00 out, $0.40 cached (per 1M). `gpt-transcribe` is $0.0045/minute. These match `config/pricing.yaml`.

**Changed or newly noted:**
- The voice WebRTC and server-controls guides now **lead with GPT-Live** (`POST /v1/live/sessions`, `gpt-live-1.1`). The Realtime `/v1/realtime/calls` flow is still documented lower on the same pages and is not deprecated. ADR-0002 still holds.
- **H1 sharpened:** the `gpt-transcribe` model page says "committed turns in Realtime sessions over WebSocket", and its endpoint table lists `v1/realtime`: **Not supported** and `v1/realtime/transcription_sessions`: Supported. No language list (Hindi) is published. Whether input transcription with `gpt-transcribe` works in a WebRTC `/v1/realtime/calls` session stays **UNVERIFIED until the live probe**.
  - Owner decision (2026-11-27): if the probe fails, stop and ask. Do not switch models silently.
  - Until it passes, voice answers with no transcript return `needs_confirmation`.
- **New H10:** it is undocumented whether the WebRTC-only `output_audio_buffer.*` events also reach a **sideband** connection. Phase 2 measures speaking-state latency in the **browser**, from the data channel, where these events are documented [S1, S8].

**Responses API structured outputs** (used by the ENG-03 tier-2 rubric grader):
- https://developers.openai.com/api/docs/guides/structured-outputs and https://developers.openai.com/api/reference/resources/responses/methods/create
- The request is `POST /v1/responses` with `text: {format: {type: "json_schema", name, schema, strict: true}}`. `name`, `schema` and `type` are required; `strict` is optional and defaults to `false`.
- The output is a `message` item in `output[]` whose `content[]` has `{type: "output_text", text}`. The SDK helper is `output_text`.
- `gpt-6-luna`: "`reasoning.effort` supports `none`, `low`, `medium` (default), `high`, `xhigh`, and `max`", and `structured_outputs` is supported (https://developers.openai.com/api/docs/models/gpt-6-luna).

**Text-to-speech** (used only by `scripts/make_audio_fixtures.py`, OBS-04):
- https://developers.openai.com/api/docs/guides/text-to-speech
- "The `tts-1`, `tts-1-hd`, and `gpt-4o-mini-tts` models are deprecated and will shut down on January 6, 2027. Migrate to `gpt-realtime-2.1-mini` using the Realtime API." Also: "`gpt-realtime-2.1-mini` isn't a supported model for `/v1/audio/speech`."
- Owner decision (2026-11-27): use `gpt-4o-mini-tts` for the fixtures until shutdown.
- Request fields are `model`, `voice` (`marin` and `cedar` recommended), `input`, `instructions` and `response_format` (`wav` = "Uncompressed WAV audio").
- Terms: "Our usage policies require you to provide a clear disclosure to end users that the TTS voice they are hearing is AI-generated and not a human voice." This is recorded in the fixture manifest.

**Unverified (live only, owner adds the key after the keyless gates):** H1, H2, H3, H4, H10.

**Sideband event shapes used by the Phase 2 worker** (client-events, server-events and realtime-conversations pages, accessed 2026-11-27; field lists from long pages were read partly through the fetch tool's summary, as marked):
- `response.create` nests its per-response overrides as `{"type":"response.create","response":{...}}`. The guide's verbatim example is `{"type": "response.create", "response": {"output_modalities": ["text"]}}`. The `response` fields include `instructions`, `tools`, `tool_choice`, `conversation` (`auto`/`none`) and `input` (summary). They "will override the Session's configuration for this Response only." The worker uses `response.instructions` to voice the engine's authored text after on-screen controls (hint, repeat, resume, next, test).
- `conversation.item.create` with a message item, verbatim example: `{"type":"conversation.item.create","item":{"type":"message","role":"user","content":[{"type":"input_text","text":"hi"}]}}`. Roles: system uses `input_text`; user uses `input_text`/`input_audio`/`input_image`; assistant uses `output_text`/`output_audio` (summary). **Not used in Phase 2.**
- `input_audio_buffer.speech_started` has `item_id` ("The ID of the user message item that will be created when speech stops"). `input_audio_buffer.committed` has `item_id` and `previous_item_id` (summary).
- `conversation.item.input_audio_transcription.completed` has `item_id`, "The ID of the item containing the audio that is being transcribed". So it is the same user item as in `speech_started` and `committed`. This is inferred from the field descriptions; no single sentence states it.
- `session.update`, verbatim: "The client may send this event at any time to update any field except for `voice` and `model`." The worker changes `instructions` when the engine switches TEACHING ↔ ASSESSMENT (ENG-02).

## J. Phase 4 additions (accessed 2026-11-28)

**Embeddings** (worker embedding job):
- Sources: https://developers.openai.com/api/reference/resources/embeddings/methods/create and https://developers.openai.com/api/docs/guides/embeddings
- **Request** `POST /v1/embeddings`:
  - `input`: a string or an array of strings. The limits, quoted: "The input must not exceed the max input tokens for the model (8192 tokens for all embedding models), cannot be an empty string, and any array must be 2048 dimensions or less". Also: "all embedding models enforce a maximum of 300,000 tokens summed across all inputs in a single request".
  - `model`: e.g. `text-embedding-3-small`.
  - Optional fields: `dimensions` ("Only supported in `text-embedding-3` and later models"), `encoding_format` (`float` by default, or `base64`), `user`.
- **Response:** `{object: "list", data: [{object: "embedding", embedding, index}], model, usage: {prompt_tokens, total_tokens}}`.
- **Dimension:** "By default, the length of the embedding vector is `1536` for `text-embedding-3-small`". This matches `vector(1536)` (owner decision 2026-11-28).

**TTS accent** (accent-neutrality fixtures):
- Source: https://developers.openai.com/api/docs/guides/text-to-speech
- Quoted: "`gpt-4o-mini-tts` lets you use prompts to control these aspects of speech:", with a list that includes "Accent".
- The `instructions` field carries that prompt in every example on the page. The deprecation notice (shutdown 2027-01-06) still applies.

**PostgreSQL, for the retrieval index** (not OpenAI; recorded here for one place to look):
- The `jsonb_to_tsvector(regconfig, jsonb, jsonb)` signature and the `["string"]` filter are documented at https://www.postgresql.org/docs/18/functions-textsearch.html.
- Its volatility comes from the server catalog: `pg_proc.provolatile = 'i'` (IMMUTABLE) on PostgreSQL 18.7, our `pgvector/pgvector:0.8.7-pg18-trixie` image. The one-argument-config-less form is `s` (STABLE). So the generated column must pass an explicit `regconfig`.

## K. Phase 5 additions (accessed 2026-11-28)

**Transcription log-probabilities** (REL-02 low-confidence gate):
- Sources: https://developers.openai.com/api/reference/resources/realtime/server-events (schema read partly through the fetch summary) and https://developers.openai.com/api/reference/resources/realtime/subresources/calls/methods/create (verbatim).
- The calls-create `session` object takes `include: optional array of "item.input_audio_transcription.logprobs"`, described as "Include logprobs for input audio transcription". So it can be set in the session config sent to `POST /v1/realtime/calls`.
- **`...input_audio_transcription.completed` and `.delta`:** `logprobs` is an optional array of `{token: string, logprob: number, bytes: number[]}` or null. The delta event says: "These can be enabled by configuring the session with `"include": ["item.input_audio_transcription.logprobs"]`".
- **What the gate does:** BoloGuru computes the mean `logprob` over the completed event's tokens. When `logprobs` is absent, no confidence gate is applied (the parser's own `needs_confirmation` still applies).

**Retries** (REL-05):
- Sources: https://developers.openai.com/api/docs/guides/rate-limits and https://developers.openai.com/api/docs/guides/error-codes.
- **`Retry-After`:** "Treat this value as a minimum: wait at least that long and add a small random delay so multiple clients don't retry at the same time."
- **Do not retry:** "Don't retry quota, billing, or other errors that require you to take action." The 429 codes that need action are `credit_balance_exhausted`, `organization_spend_limit_exceeded`, `project_spend_limit_exceeded` and `organization_usage_limit_exceeded`; the type can be `insufficient_quota`.
- **Retryable:** 429 `slow_down` (`rate_limit_error`) and 503 `server_is_overloaded` (`service_unavailable_error`: "Follow the `Retry-After` header when it's present, then retry your request").

**Sideband disconnects:** still **UNVERIFIED (H3)**. The Realtime section of https://developers.openai.com/api/docs/guides/voice-server-controls says nothing on reconnecting with the same `call_id`, or on what happens to the call when the sideband closes. The only GPT-Live text about reconnects concerns a different API.
- BoloGuru attempts the reconnect within `VOICE_SIDEBAND_RECOVERY_SECONDS` and always keeps the graceful end-and-resume path.
