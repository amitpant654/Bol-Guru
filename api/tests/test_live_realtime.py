"""Live provider probes (`make test-live`), skipped with a reason without OPENAI_API_KEY.

- ENG-03 tier 2: the rubric grader against the real Responses API.
- H1/H2 (docs/research/openai-realtime.md §H, §I): input transcription with
  OPENAI_TRANSCRIBE_MODEL in a Realtime session, and whether `languages: ["hi", "en"]` is
  accepted. This probe uses a WebSocket session (`?model=`, research §B / openai-python), so it
  checks the model and the language hints. H1 *over WebRTC* is checked by the live voice E2E
  (tests/e2e/phase2.live.spec.ts): its graded attempts must have answer_source "transcript".
  Audio is sent as 16-bit mono PCM at 24 kHz, assumed to be the session's default input format.
  If the server rejects it, the error event fails this test with the provider's message.
"""

import asyncio
import base64
import json
import os
import wave
from pathlib import Path
from typing import Any

import pytest
import websockets

from app.config import settings
from app.grading.rubric import grade_reasoning

KEY = os.environ.get("OPENAI_API_KEY", "").strip()
FIXTURES = Path("/fixtures/audio")
pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(not KEY, reason="OPENAI_API_KEY is not set; live provider test not run"),
]


async def test_rubric_grader_live() -> None:
    r = await grade_reasoning(
        settings,
        question="What is 1/2 + 1/4?",
        criterion="Explains making the denominators the same first, scaling the numerator too.",
        explanation="aadha matlab do chauthai, do chauthai aur ek chauthai teen chauthai",
    )
    assert r.grader == "rubric_model", r.evidence
    assert r.verdict in ("correct", "incorrect", "needs_confirmation")
    assert r.confidence is not None and 0 <= r.confidence <= 1


def pcm(clip: str) -> bytes:
    path = FIXTURES / f"{clip}.wav"
    if not path.exists():
        pytest.skip(f"{path} missing: run `make audio-fixtures` first")
    with wave.open(str(path)) as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (1, 2, 24_000), (
            "fixture is not 24 kHz mono 16-bit"
        )
        return bytes(w.readframes(w.getnframes()))


async def transcribe(clip: str, transcription: dict[str, Any]) -> dict[str, Any]:
    base = settings.openai_base_url.rstrip("/").replace("https://", "wss://")
    url = f"{base}/realtime?model={settings.openai_realtime_model}"
    async with websockets.connect(url, additional_headers={"Authorization": f"Bearer {KEY}"}) as ws:
        await ws.send(
            json.dumps(
                {
                    "type": "session.update",
                    "session": {
                        "type": "realtime",
                        "output_modalities": ["text"],
                        "audio": {
                            "input": {"transcription": transcription, "turn_detection": None}
                        },
                    },
                }
            )
        )
        await ws.send(
            json.dumps(
                {"type": "input_audio_buffer.append", "audio": base64.b64encode(pcm(clip)).decode()}
            )
        )
        await ws.send(json.dumps({"type": "input_audio_buffer.commit"}))
        async with asyncio.timeout(30):
            async for raw in ws:
                event: dict[str, Any] = json.loads(raw)
                if event["type"] in (
                    "conversation.item.input_audio_transcription.completed",
                    "conversation.item.input_audio_transcription.failed",
                    "error",
                ):
                    return event
    raise AssertionError("socket closed without a transcription event")


async def test_h1_transcription_model_works_in_a_realtime_session() -> None:
    event = await transcribe("three_fourths", {"model": settings.openai_transcribe_model})
    assert event["type"] == "conversation.item.input_audio_transcription.completed", event
    print("H1 transcript:", event["transcript"], "usage:", event.get("usage"))


async def test_h2_hindi_language_hints_are_accepted() -> None:
    event = await transcribe(
        "test_lo", {"model": settings.openai_transcribe_model, "languages": ["hi", "en"]}
    )
    assert event["type"] == "conversation.item.input_audio_transcription.completed", event
    print("H2 transcript:", event["transcript"], "languages:", event.get("languages"))
