# ADR-0006: Voice runtime: worker code sharing, sideband client, control routing and latency

- Status: accepted (Phase 2). This closes ADR-0001's open item on the sideband client.
- Date: 2026-11-27
- Spec: VOICE-02..08, ENG-01..06, OBS-01, SAFE-04
- Evidence: [docs/research/openai-realtime.md](../research/openai-realtime.md) §A–C and §I; [docs/research/docker.md](../research/docker.md) "Phase 2 additions"

## Context
The sideband (VOICE-05) runs in the worker. Tool calls (VOICE-06) need the same engine, grading, content queries and DB models as the API's text mode (UX-03). Text mode must run "the same deterministic engine". Two copies of that code would drift.

## Decisions

### 1. The worker runs from the API image
- The `worker` compose service builds the `api` image and runs `python -m app.worker`.
- The engine, grading, tools and sideband live in `api/app/`, with one lockfile and one test harness. The contract tests share the API's database fixtures.
- The Phase 0 `worker/` package (heartbeat only) moves into `app/worker.py`, and `worker/` is removed.
- Options considered:
  - A uv path dependency from `worker/` on the api project. Rejected: the api project would have to become a buildable package, and the worker tests would need a copy of the DB fixtures.
  - The worker calls an internal API endpoint for each tool. Rejected: it adds a new authenticated internal surface and a network hop to every tool round-trip.

### 2. Sideband client: `websockets` 17.4
- A thin dependency. The URL is derived from `OPENAI_BASE_URL` (`https` → `wss`, then `/realtime?call_id=`), so tests can point the same code at a test-only fake server.
- openai-python's `client.realtime.connect` was the alternative. Rejected: a large dependency for ~10 event types, and its reconnect behaviour is SDK-specific, not a server guarantee (research §B).

### 3. Control routing
- On-screen controls (pause, resume, repeat, hint, stop) call `POST /api/lessons/{id}/control`, so the engine sees every control (hint counts, checkpoints).
- For voice sessions the API publishes the authored follow-up to Redis `voice:{id}:cmd`. The worker that holds the lease turns it into `conversation.item.create` + `response.create` on the sideband.
- Pause also mutes the mic track in the browser and sends `response.cancel` + `output_audio_buffer.clear` on the data channel. Neither is a tool call: the browser never executes tools (VOICE-06).
- UI events go from the worker to Redis pub/sub `lesson:{id}:events`, then to the API SSE endpoint, then to the browser (VOICE-07), with the ENG-08 envelope.

### 4. Latency is measured in the browser
- Time to first audio and turn latency need `output_audio_buffer.started`.
- That event is documented for WebRTC, so the data channel gets it, but whether it reaches the sideband is undocumented (research H10).
- The browser posts bounded timing samples to `POST /api/lessons/{id}/metrics`. The worker records tool RTT and usage (`response.done.usage`, transcription usage), and cost comes from `config/pricing.yaml`.

### 5. Idempotency has two layers
- Provider tool `call_id`s are deduplicated in Redis by the worker (a duplicate gets the cached output).
- `attempts` has `UNIQUE(session_id, attempt_key)` (ENG-05).
- The worker derives `attempt_key` from the transcript item when one exists (`item:<item_id>:<question_id>`), so a model that re-invents keys can't double-grade one spoken answer.

## Consequences
- The worker image is bigger (FastAPI is included, unused at runtime). That's acceptable.
- `make test` drops the `worker-test` service, because the worker tests run in `api-test`.
- Swapping the provider (ADR-0002 risk) stays contained in `app/voice/`.
