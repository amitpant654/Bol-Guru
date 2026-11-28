"""VOICE-02/03, DEP-03, SAFE-04: POST /api/voice/session against a test double of
POST /v1/realtime/calls (httpx.MockTransport; tests only)."""

import json
import uuid
from functools import partial
from typing import Any

import httpx
import pytest
from pydantic import SecretStr

from app.config import settings
from app.deps import SessionLocal, redis_client
from app.models import LessonSession
from app.routers.voice import ATTACH_QUEUE
from app.voice import realtime
from tests.conftest import NewClient, csrf
from tests.roles import as_student

LESSON = "math.c6.fractions.o3-add-unlike.lesson"
OFFER = "v=0\r\no=- 1 2 IN IP4 127.0.0.1\r\ns=-\r\n"
BODY = {"sdp": OFFER, "purpose": "student_lesson", "lesson_id": LESSON, "locale": "en-IN"}


@pytest.fixture
def keyed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "openai_api_key", SecretStr("sk-test-not-real"))
    monkeypatch.setattr(settings, "openai_realtime_model", "gpt-realtime-2.1")


def provider(monkeypatch: pytest.MonkeyPatch, status: int = 201) -> list[httpx.Request]:
    seen: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if status != 201:
            return httpx.Response(status, json={"error": {"message": "nope"}})
        return httpx.Response(
            201,
            text="v=0 answer",
            headers={
                "Content-Type": "application/sdp",
                "Location": "/v1/realtime/calls/rtc_test123",
            },
        )

    monkeypatch.setattr(
        realtime,
        "create_call",
        partial(realtime.create_call, transport=httpx.MockTransport(handle)),
    )
    return seen


def parts(request: httpx.Request) -> dict[str, tuple[str, str]]:
    """Parse the multipart body into {name: (content_type, text)}."""
    ctype = request.headers["content-type"]
    boundary = ctype.split("boundary=")[1].encode()
    out = {}
    for chunk in request.content.split(b"--" + boundary)[1:-1]:
        head, _, data = chunk[2:-2].partition(b"\r\n\r\n")  # framing CRLFs only
        h = head.decode()
        name = h.split('name="')[1].split('"')[0]
        ct = h.split("Content-Type: ")[1].split("\r\n")[0] if "Content-Type: " in h else ""
        out[name] = (ct, data.decode())
    return out


async def test_without_key_voice_is_disabled_with_reason(
    new_client: NewClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "openai_api_key", SecretStr(""))
    c, _ = await as_student(new_client)
    r = await c.post("/api/voice/session", json=BODY, headers=csrf(c))
    assert r.status_code == 503
    assert r.json()["detail"]["message"] == (
        "Voice unavailable: OPENAI_API_KEY is not set on the server"
    )


async def test_relays_offer_and_keeps_call_id_server_side(
    new_client: NewClient, monkeypatch: pytest.MonkeyPatch, keyed: None
) -> None:
    await redis_client.delete(ATTACH_QUEUE)
    seen = provider(monkeypatch)
    c, _ = await as_student(new_client)
    r = await c.post("/api/voice/session", json=BODY, headers=csrf(c))
    assert r.status_code == 201, r.text
    out: dict[str, Any] = r.json()
    assert out["sdp_answer"] == "v=0 answer"
    assert "rtc_test123" not in r.text  # VOICE-03: call_id is never exposed

    req = seen[0]
    assert req.url == httpx.URL(f"{settings.openai_base_url}/realtime/calls")
    assert req.headers["Authorization"] == "Bearer sk-test-not-real"
    assert "openai-beta" not in req.headers  # removed in GA (research §A)
    assert len(req.headers["OpenAI-Safety-Identifier"]) == 64
    p = parts(req)
    assert p["sdp"] == ("application/sdp", OFFER)
    ctype, raw = p["session"]
    session = json.loads(raw)
    assert ctype == "application/json"
    assert session["type"] == "realtime" and session["model"] == "gpt-realtime-2.1"
    assert session["audio"]["input"]["transcription"] == {"model": settings.openai_transcribe_model}
    assert session["audio"]["output"]["voice"] == settings.openai_realtime_voice
    assert {t["name"] for t in session["tools"]} == {
        "get_lesson_context",
        "get_student_progress",
        "get_next_question",
        "evaluate_answer",
        "get_remediation",
        "set_authored_content_step",
        "end_lesson",
        "find_reviewed_answer",
    }
    assert "I can only help with your school lessons" in session["instructions"]
    assert session["include"] == ["item.input_audio_transcription.logprobs"]  # REL-02

    async with SessionLocal() as db:
        row = await db.get(LessonSession, uuid.UUID(out["voice_session_id"]))
        assert row is not None and row.call_id == "rtc_test123" and row.mode == "voice"
    raw_queued = await redis_client.lpop(ATTACH_QUEUE)
    assert isinstance(raw_queued, bytes)
    queued = json.loads(raw_queued)
    assert queued == {"session_id": out["voice_session_id"], "call_id": "rtc_test123"}


async def test_provider_error_is_reported_and_session_ended(
    new_client: NewClient, monkeypatch: pytest.MonkeyPatch, keyed: None
) -> None:
    provider(monkeypatch, status=400)  # not retryable (429 is covered in test_retry.py)
    c, _ = await as_student(new_client)
    r = await c.post("/api/voice/session", json=BODY, headers=csrf(c))
    assert r.status_code == 502
    assert "HTTP 400" in r.json()["detail"]["message"]


async def test_parent_purpose_is_not_available_yet(new_client: NewClient, keyed: None) -> None:
    c, _ = await as_student(new_client)
    r = await c.post(
        "/api/voice/session", json={**BODY, "purpose": "parent_assistant"}, headers=csrf(c)
    )
    assert r.status_code == 422


async def test_rate_limited(
    new_client: NewClient, monkeypatch: pytest.MonkeyPatch, keyed: None
) -> None:
    provider(monkeypatch)
    c, child = await as_student(new_client)
    await redis_client.set(f"student:{child}:voice:sessions", 10, ex=60)
    r = await c.post("/api/voice/session", json=BODY, headers=csrf(c))
    assert r.status_code == 429


def test_sideband_url_follows_base_url() -> None:
    cfg = settings.model_copy(update={"openai_base_url": "https://api.openai.com/v1"})
    assert realtime.sideband_url(cfg, "rtc_1") == "wss://api.openai.com/v1/realtime?call_id=rtc_1"
    cfg = settings.model_copy(update={"openai_base_url": "http://fake:9000/v1"})
    assert realtime.sideband_url(cfg, "rtc_1") == "ws://fake:9000/v1/realtime?call_id=rtc_1"
