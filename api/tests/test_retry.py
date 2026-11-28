"""REL-05: provider retries (app/providers.py) and what the child sees when voice is busy."""

import json
from functools import partial
from typing import Any

import httpx
import pytest
from pydantic import SecretStr

from app import providers
from app.config import settings
from app.grading.rubric import grade_with_rubric
from app.voice import realtime
from tests.conftest import NewClient, csrf
from tests.roles import as_student

KEYED = settings.model_copy(update={"openai_api_key": SecretStr("sk-test-not-real")})


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    waits: list[float] = []

    async def fake_sleep(s: float) -> None:
        waits.append(s)

    monkeypatch.setattr(providers, "sleep", fake_sleep)
    return waits


def sequence(*responses: httpx.Response | Exception) -> tuple[httpx.MockTransport, list[int]]:
    calls: list[int] = []
    items = list(responses)

    def handle(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        item = items.pop(0) if len(items) > 1 else items[0]
        if isinstance(item, Exception):
            raise item
        return item

    return httpx.MockTransport(handle), calls


def answer() -> httpx.Response:
    return httpx.Response(201, text="v=0 answer", headers={"Location": "/v1/realtime/calls/rtc_x"})


def slow_down(retry_after: str | None = None) -> httpx.Response:
    headers = {"Retry-After": retry_after} if retry_after else {}
    return httpx.Response(
        429, headers=headers, json={"error": {"type": "rate_limit_error", "code": "slow_down"}}
    )


async def create(transport: httpx.MockTransport) -> realtime.CallResult:
    return await realtime.create_call(KEYED, "v=0", {"type": "realtime"}, "sid", transport)


async def test_429_with_retry_after_waits_at_least_that_long_then_succeeds(
    no_waiting: list[float],
) -> None:
    transport, calls = sequence(slow_down("2"), answer())
    r = await create(transport)
    assert r.ok and r.call_id == "rtc_x" and len(calls) == 2
    assert 2.0 <= no_waiting[0] <= 2.25


async def test_429_without_retry_after_backs_off_exponentially(no_waiting: list[float]) -> None:
    transport, calls = sequence(slow_down(), slow_down(), answer())
    assert (await create(transport)).ok and len(calls) == 3
    assert no_waiting[0] < no_waiting[1]


async def test_persistent_429_gives_up_after_the_budget(no_waiting: list[float]) -> None:
    transport, calls = sequence(slow_down())
    r = await create(transport)
    assert (r.ok, r.status, r.needs_action) == (False, 429, False)
    assert len(calls) == providers.RETRIES + 1


async def test_quota_errors_are_never_retried() -> None:
    transport, calls = sequence(
        httpx.Response(
            429, json={"error": {"type": "insufficient_quota", "code": "credit_balance_exhausted"}}
        )
    )
    r = await create(transport)
    assert (r.ok, r.needs_action, len(calls)) == (False, True, 1)


async def test_timeouts_are_retried_then_succeed() -> None:
    transport, calls = sequence(httpx.ReadTimeout("slow"), answer())
    assert (await create(transport)).ok and len(calls) == 2


async def test_rubric_grader_retries_then_grades_or_stays_ungraded() -> None:
    ok = httpx.Response(
        200,
        json={
            "output": [
                {
                    "type": "message",
                    "content": [
                        {
                            "type": "output_text",
                            "text": json.dumps(
                                {"criterion_met": True, "confidence": 0.9, "evidence": "ok"}
                            ),
                        }
                    ],
                }
            ]
        },
    )
    transport, calls = sequence(
        httpx.Response(503, json={"error": {"code": "server_is_overloaded"}}), ok
    )
    r = await grade_with_rubric(
        KEYED, subject="english", question="q", criterion="c", answer="a", transport=transport
    )
    assert r.verdict == "correct" and len(calls) == 2
    transport, _ = sequence(httpx.Response(503, json={}))
    r = await grade_with_rubric(
        KEYED, subject="english", question="q", criterion="c", answer="a", transport=transport
    )
    assert (r.verdict, r.grader) == ("ungraded", "none")  # never fabricated


@pytest.mark.parametrize(
    ("response", "error"),
    [
        (slow_down(), "voice_busy"),
        (
            httpx.Response(429, json={"error": {"code": "project_spend_limit_exceeded"}}),
            "voice_unavailable",
        ),
    ],
)
async def test_child_sees_an_honest_reason_and_text_mode(
    new_client: NewClient, monkeypatch: pytest.MonkeyPatch, response: httpx.Response, error: str
) -> None:
    monkeypatch.setattr(settings, "openai_api_key", SecretStr("sk-test-not-real"))
    monkeypatch.setattr(settings, "openai_realtime_model", "gpt-realtime-2.1")
    transport, _ = sequence(response)
    monkeypatch.setattr(realtime, "create_call", partial(realtime.create_call, transport=transport))
    c, _ = await as_student(new_client)
    body: dict[str, Any] = {
        "sdp": "v=0\r\no=- 1 2 IN IP4 127.0.0.1\r\ns=-\r\n",
        "purpose": "student_lesson",
        "locale": "en-IN",
        "lesson_id": "math.c6.fractions.o3-add-unlike.lesson",
    }
    r = await c.post("/api/voice/session", json=body, headers=csrf(c))
    assert r.status_code == 503 and r.json()["detail"]["error"] == error
    assert "text mode" in r.json()["detail"]["message"]
