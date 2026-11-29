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
from app.models import LessonSession, ParentSession
from app.routers.voice import ATTACH_QUEUE
from app.voice import realtime
from tests.conftest import NewClient, csrf
from tests.roles import as_guardian, as_staff, as_student

LESSON = "math.c6.fractions.o3-add-unlike.lesson"
OFFER = "v=0\r\no=- 1 2 IN IP4 127.0.0.1\r\ns=-\r\n"
BODY = {"sdp": OFFER, "purpose": "student_lesson", "lesson_id": LESSON, "locale": "en-IN"}


@pytest.fixture
def keyed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "openai_api_key", SecretStr("sk-test-not-real"))
    monkeypatch.setattr(settings, "openai_realtime_model", "gpt-realtime-2.1")


def provider(
    monkeypatch: pytest.MonkeyPatch, status: int = 201, call_id: str = "rtc_test123"
) -> list[httpx.Request]:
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
                "Location": f"/v1/realtime/calls/{call_id}",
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


PARENT = {"sdp": OFFER, "purpose": "parent_assistant", "locale": "en-IN"}
PARENT_TOOLS = {
    "get_child_report",
    "get_schedule",
    "preview_schedule_change",
    "confirm_schedule_change",
}


async def test_each_purpose_has_its_own_caller(new_client: NewClient, keyed: None) -> None:
    """PARENT-01: a student can't open a parent session, a guardian can't open a lesson."""
    student, _ = await as_student(new_client)
    r = await student.post("/api/voice/session", json=PARENT, headers=csrf(student))
    assert r.status_code == 403
    guardian, _ = await as_guardian(new_client)
    r = await guardian.post("/api/voice/session", json=BODY, headers=csrf(guardian))
    assert r.status_code == 403
    reviewer = await as_staff(new_client, "reviewer")
    r = await reviewer.post("/api/voice/session", json=PARENT, headers=csrf(reviewer))
    assert r.status_code == 403


async def test_parent_session_gets_parent_tools_only(
    new_client: NewClient, monkeypatch: pytest.MonkeyPatch, keyed: None
) -> None:
    seen = provider(monkeypatch)
    c, child = await as_guardian(new_client)
    await redis_client.delete(ATTACH_QUEUE)
    r = await c.post("/api/voice/session", json=PARENT, headers=csrf(c))
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["view"] is None and "call_id" not in json.dumps(body)
    session = json.loads(parts(seen[0])["session"][1])
    assert {t["name"] for t in session["tools"]} == PARENT_TOOLS  # SAFE-04 allow-list
    assert f"child_id {child}" in session["instructions"]
    assert "evaluate_answer" not in json.dumps(session)
    async with SessionLocal() as db:
        row = await db.get(ParentSession, uuid.UUID(body["voice_session_id"]))
        assert row is not None and row.call_id == "rtc_test123" and row.status == "active"
    raw = await redis_client.lpop(ATTACH_QUEUE)
    assert isinstance(raw, bytes)
    job = json.loads(raw)
    assert job["purpose"] == "parent_assistant" and job["call_id"] == "rtc_test123"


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


async def test_typed_answer_updates_the_voice_tutor(
    new_client: NewClient, monkeypatch: pytest.MonkeyPatch, keyed: None
) -> None:
    provider(monkeypatch, call_id=f"rtc_{uuid.uuid4().hex}")
    client, _ = await as_student(new_client)
    response = await client.post("/api/voice/session", json=BODY, headers=csrf(client))
    assert response.status_code == 201
    sid = response.json()["voice_session_id"]
    await client.post(f"/api/lessons/{sid}/control", json={"action": "next"}, headers=csrf(client))
    channel = f"voice:{sid}:cmd"
    pubsub = redis_client.pubsub()
    await pubsub.subscribe(channel)
    try:
        # Consume the subscribe acknowledgement before waiting for the actual command.
        await pubsub.get_message(timeout=1)
        result = await client.post(
            f"/api/lessons/{sid}/turn",
            json={"text": "3/4", "attempt_key": uuid.uuid4().hex}, headers=csrf(client),
        )
        assert result.status_code == 200
        message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=2)
        assert message is not None
        command = json.loads(message["data"])
        assert command["action"] == "typed_answer"
        assert command["view"]["state_version"] == result.json()["view"]["state_version"]
    finally:
        await pubsub.unsubscribe(channel)
        await pubsub.aclose()


async def test_hinglish_call_starts_with_openai_voice_in_requested_style(
    new_client: NewClient, monkeypatch: pytest.MonkeyPatch, keyed: None
) -> None:
    seen = provider(monkeypatch, call_id="rtc_hinglish_initial")
    client, _ = await as_student(new_client)
    response = await client.post(
        "/api/voice/session", json={**BODY, "explanation_style": "hinglish"},
        headers=csrf(client),
    )
    assert response.status_code == 201, response.text
    assert response.json()["view"]["explanation_style"] == "hinglish"
    session = json.loads(parts(seen[0])["session"][1])
    assert seen[0].headers["Authorization"] == "Bearer sk-test-not-real"
    assert session["audio"]["output"]["voice"] == settings.openai_realtime_voice
    assert "Use everyday spoken Hindi" in session["instructions"]
    assert "English for technical subject terms" in session["instructions"]
    assert (
        "Read English example sentences and equations exactly as authored"
        in session["instructions"]
    )
    assert "sk-test-not-real" not in response.text


async def test_hinglish_voice_start_cannot_explain_a_chapter_test(
    new_client: NewClient, monkeypatch: pytest.MonkeyPatch, keyed: None
) -> None:
    seen = provider(monkeypatch)
    client, _ = await as_student(new_client)
    started = await client.post(
        "/api/lessons", json={"lesson_id": LESSON, "locale": "en-IN"}, headers=csrf(client)
    )
    assert started.status_code == 201, started.text
    session_id = started.json()["session_id"]
    test = await client.post(
        f"/api/lessons/{session_id}/control", json={"action": "test"}, headers=csrf(client)
    )
    assert test.status_code == 200, test.text
    response = await client.post(
        "/api/voice/session", json={**BODY, "resume": True, "explanation_style": "hinglish"},
        headers=csrf(client),
    )
    assert response.status_code == 409, response.text
    assert seen == []
