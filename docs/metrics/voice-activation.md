# Production voice activation — 30 November 2026

The owner instructed: turn voice on and treat the current lesson content as approved.

Update, 30 November 2026: the owner removed the weekly three-session limit. Student and parent voice starts now use only a short duplicate-start reservation. Existing weekly counters are ignored; no Monday reset or Redis cleanup is required. The historical allowance measurements below describe the earlier release.

## Changes and approval provenance

- All 262 existing language variants were marked approved: 131 English and 131 Hindi. Each transition has an audit entry containing locale, previous status, body hash and `approval_source: project_owner_instruction_2026-11-30`. Notes identify this as project-owner approval; no teacher identity or native-speaker qualification was invented. Existing native-review flags were preserved.
- The existing funded OpenAI key was installed as a Production server secret without printing it or committing it. It is not enabled in Preview. Model access checks returned HTTP 200 for the unchanged `gpt-realtime-2.1`, `gpt-transcribe`, `gpt-6-luna` and `text-embedding-3-small` settings.
- Production voice starts now require a live worker heartbeat before making a provider call.
- The agreed allowance is enforced atomically in Redis: three successful sessions per family/parent account per week, resetting Monday in Asia/Kolkata. Student and parent-assistant calls share the allowance. Failed starts release their reservations; crashed starts expire after 180 seconds. Reconnecting a charged lesson does not consume another slot, and simultaneous starts cannot bypass the limit. Shared demo profiles share one allowance.
- Existing server-enforced 20-minute call caps and hourly rate limits remain. Provider billing/quota failures retain their existing explicit unavailable response.

## Hosted result

- Production deployment `dpl_99wyGjBRpxPBy5WRTTB9esv9svgC` reached Ready and serves [bologuru-beta.vercel.app](https://bologuru-beta.vercel.app).
- The `voice` daemon has an active `iad1=1` override: one healthy 1 GiB instance. Configuration still defaults to stopped; the override persists across deployments.
- Public health reports `status: ok`, database/Redis/worker healthy and voice configured.
- A real Chrome WebRTC smoke test used the public Asha synthetic login and a fake, muted microphone. `/api/voice/session` returned HTTP 201; the peer connection reached `connected` and received 10,231 bytes of actual inbound audio. Events included `session.updated`, `response.created`, `response.output_audio_transcript.delta` and `output_audio_buffer.started`, with no provider errors.
- The call was stopped through the actual lesson control endpoint (HTTP 200), and its peer connection and synthetic tracks were closed. Only the smoke-test session's allowance was restored, with an audit entry; no learner answers, scores or grades were fabricated.

## Checks and limits

- Five real-Redis tests passed: India week boundary, failed-start release, reconnect accounting, 20 concurrent start attempts limited to three, and duplicate pending-start rejection. Test keys were isolated and deleted afterward.
- The worker-readiness test passed and asserts that an absent worker triggers HTTP 503 before database work or provider invocation.
- Ruff and formatting checks passed for the changed voice modules/tests. Targeted mypy with imported-module diagnostics suppressed passed for the changed files. An unrestricted typecheck also surfaced nine pre-existing errors in `report_details.py`, `tutor/service.py` and `schedule.py`; this work does not claim the full backend check is green.
- The final source snapshot passed the redacted secret scan with no leaks. The OpenAI key remains a server environment secret.
- The live test proves a short WebRTC/audio connection, not a full 20-minute lesson, five simultaneous live calls, native Hindi listening quality or all speech-grading scenarios. Those longer evaluations remain unrun.
- The temporary cleanup script initially hit an ORM expiration error while printing after its committed refund; correcting the script's session option and rerunning the idempotent check confirmed the final state.

## Worker operation

The owner chose manual testing-window operation to stay within free hosting quotas. The worker is running now and is not automatically scheduled to stop. After a window, drain active calls before scaling it to zero:

```sh
npm exec --yes --package=vercel -- vercel daemons scale voice iad1=0 --project prj_gWxCYnEAhoVk6R3MDAEpddpf4OfQ --environment production --scope amitpant239-2552s-projects
```

Use `iad1=1` to start the next window and confirm the health heartbeat before inviting voice use. Do not infer that continuous 24/7 daemon operation fits the agreed free tier.

Provider API behavior follows the existing [voice runtime decision](../decisions/0006-voice-runtime.md) and [OpenAI research](../research/openai-realtime.md). Current official [Realtime connection documentation](https://developers.openai.com/api/docs/guides/realtime-webrtc) was consulted; the smoke test exercised the app's existing SDP relay and sideband configuration without changing model or language behavior.
