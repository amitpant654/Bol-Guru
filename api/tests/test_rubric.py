"""ENG-03 tier 2: the rubric grader's request shape and verdict mapping, against a test double
of the Responses API (httpx.MockTransport; tests only)."""

import json
from typing import Any

import httpx
from pydantic import SecretStr

from app.config import settings
from app.grading.rubric import NO_KEY, RubricResult, grade_reasoning

KEYED = settings.model_copy(update={"openai_api_key": SecretStr("sk-test-not-real")})
ARGS: dict[str, str] = {
    "question": "What is 1/2 + 1/4?",
    "criterion": "Makes denominators the same first",
    "explanation": "aadha matlab do chauthai, do chauthai aur ek chauthai teen chauthai",
}


def responder(
    out: dict[str, Any] | None, status: int = 200
) -> tuple[httpx.MockTransport, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if out is None:
            return httpx.Response(status, json={"error": {"message": "boom"}})
        body = {
            "output": [
                {"type": "message", "content": [{"type": "output_text", "text": json.dumps(out)}]}
            ]
        }
        return httpx.Response(status, json=body)

    return httpx.MockTransport(handle), seen


async def grade(transport: httpx.MockTransport) -> RubricResult:
    return await grade_reasoning(
        KEYED,
        question=ARGS["question"],
        criterion=ARGS["criterion"],
        explanation=ARGS["explanation"],
        transport=transport,
    )


async def test_no_key_is_ungraded_with_reason() -> None:
    cfg = settings.model_copy(update={"openai_api_key": SecretStr("")})
    r = await grade_reasoning(
        cfg, question=ARGS["question"], criterion=ARGS["criterion"], explanation=ARGS["explanation"]
    )
    assert (r.verdict, r.grader, r.evidence) == ("ungraded", "none", {"reason": NO_KEY})


async def test_confident_pass_and_request_shape() -> None:
    transport, seen = responder(
        {"criterion_met": True, "confidence": 0.92, "evidence": "do chauthai"}
    )
    r = await grade(transport)
    assert (r.verdict, r.grader, r.model, r.confidence) == (
        "correct",
        "rubric_model",
        settings.openai_grader_model,
        0.92,
    )
    req = seen[0]
    assert req.url == httpx.URL(f"{settings.openai_base_url}/responses")
    assert req.headers["Authorization"] == "Bearer sk-test-not-real"
    body = json.loads(req.content)
    assert body["model"] == settings.openai_grader_model
    assert body["text"]["format"]["type"] == "json_schema" and body["text"]["format"]["strict"]
    assert body["reasoning"] == {"effort": "none"}


async def test_confident_fail() -> None:
    transport, _ = responder({"criterion_met": False, "confidence": 0.9, "evidence": ""})
    assert (await grade(transport)).verdict == "incorrect"


async def test_low_confidence_needs_confirmation() -> None:
    transport, _ = responder({"criterion_met": True, "confidence": 0.4, "evidence": ""})
    assert (await grade(transport)).verdict == "needs_confirmation"


async def test_provider_error_is_ungraded_never_faked() -> None:
    transport, _ = responder(None, status=429)
    r = await grade(transport)
    assert (r.verdict, r.grader) == ("ungraded", "none")
    assert r.evidence["reason"].startswith("rubric grader error")
