"""OpenAI Realtime API (GA) calls used by BoloGuru. Every endpoint, header and field here is
recorded with its source in docs/research/openai-realtime.md (§A, §B, §D, §I).

The only provider-specific module for voice (ADR-0002: keep the migration surface small).
"""

import hashlib
import hmac
import json
from dataclasses import dataclass
from typing import Any, Literal

import httpx

from app.config import Settings
from app.providers import needs_action, with_retries

CALL_TIMEOUT_S = 20.0
Mode = Literal["TEACHING", "ASSESSMENT"]

COMMON = """You are BoloGuru, a warm, patient maths tutor for an Indian school child (Class 4-10).
Rules you must always follow:
- Speak only the authored text the tools give you (the "say" lists), in {language}. You may add a
  few friendly connecting words, but never new facts, new numbers, new questions or links.
- Never decide if an answer is right. After the child answers or explains, call evaluate_answer,
  then say what it returns. The server grades the child's own words.
- Use get_next_question to move on; the server chooses every question. Use get_remediation for
  hints. If the child says "bas karo", "stop" or similar, call end_lesson with child_requested.
- Never judge or correct the child's accent or pronunciation. Mixed Hindi-English is fine.
- If the child asks about anything that is not this lesson, or anything unsafe, say exactly:
  "{deflection}" and continue the lesson.
- Keep turns short. Ask one thing at a time and then wait for the child."""

TEACHING = """Mode: TEACHING. Explain the current authored block naturally and check understanding.
When a block has steps, call set_authored_content_step before each step so the screen highlights
it. The child may interrupt you at any time; stop and listen."""

ASSESSMENT = """Mode: ASSESSMENT (chapter test). Read each question exactly as given, word for
word. Do not explain, hint or say whether an answer is right until evaluate_answer returns. Then
say the returned text and call get_next_question with purpose "assessment"."""

LANGUAGE = {"en-IN": "English (India)", "hi-IN": "Hindi (Hinglish is fine)"}


def instructions(locale: str, mode: Mode, deflection: str) -> str:
    common = COMMON.format(language=LANGUAGE.get(locale, "English"), deflection=deflection)
    return f"{common}\n\n{ASSESSMENT if mode == 'ASSESSMENT' else TEACHING}"


def session_config(
    cfg: Settings, instructions_text: str, tools: list[dict[str, Any]]
) -> dict[str, Any]:
    """RealtimeSessionCreateRequest (research §D) with one purpose's instructions and only that
    purpose's tools (SAFE-04). Transcription language hints are not sent: whether
    gpt-transcribe accepts `hi` is unverified (H2)."""
    return {
        "type": "realtime",
        "model": cfg.openai_realtime_model,
        "instructions": instructions_text,
        "output_modalities": ["audio"],
        "audio": {
            "input": {
                "noise_reduction": {"type": "far_field"},
                "transcription": {"model": cfg.openai_transcribe_model},
                "turn_detection": turn_detection(False),
            },
            "output": {"voice": cfg.openai_realtime_voice},
        },
        "include": ["item.input_audio_transcription.logprobs"],  # REL-02 (research §K)
        "tools": tools,
        "tool_choice": "auto",
    }


VAD = {"type": "server_vad", "create_response": True, "interrupt_response": True}


def turn_detection(push_to_talk: bool) -> dict[str, Any] | None:
    """UX-03: push-to-talk turns server turn detection off (research §D)."""
    return None if push_to_talk else dict(VAD)


def safety_identifier(cfg: Settings, user_id: str) -> str:
    """A stable, non-reversible id for OpenAI-Safety-Identifier (research §A): HMAC, not the id.
    The student id for lessons, the guardian's user id for the parent assistant."""
    key = cfg.secret_key.get_secret_value().encode()
    return hmac.new(key, user_id.encode(), hashlib.sha256).hexdigest()


def error_code(body: str) -> str:
    """Only the provider's error type/code for logs, never its free text (SAFE-04)."""
    try:
        err = json.loads(body).get("error") or {}
        return f"{err.get('type') or '-'}/{err.get('code') or '-'}"[:80]
    except ValueError, AttributeError:
        return "unparsed"


@dataclass(frozen=True)
class CallResult:
    ok: bool
    status: int
    sdp_answer: str = ""
    call_id: str = ""
    error_body: str = ""
    needs_action: bool = False  # quota/billing: retrying won't help


async def create_call(
    cfg: Settings,
    sdp: str,
    session: dict[str, Any],
    safety_id: str,
    transport: httpx.AsyncBaseTransport | None = None,
) -> CallResult:
    """POST /v1/realtime/calls, multipart `sdp` + `session` (research §A). No OpenAI-Beta header."""
    files = {
        "sdp": (None, sdp, "application/sdp"),
        "session": (None, json.dumps(session), "application/json"),
    }
    headers = {
        "Authorization": f"Bearer {cfg.openai_key}",
        "Accept": "application/sdp",
        "OpenAI-Safety-Identifier": safety_id,
    }
    url = f"{cfg.openai_base_url.rstrip('/')}/realtime/calls"
    async with httpx.AsyncClient(transport=transport, timeout=CALL_TIMEOUT_S) as client:
        r = await with_retries(lambda: client.post(url, files=files, headers=headers))  # REL-05
    if r.status_code != 201:
        return CallResult(
            False, r.status_code, error_body=r.text[:500], needs_action=needs_action(r)
        )
    call_id = r.headers.get("location", "").rstrip("/").split("/")[-1]
    if not call_id:
        return CallResult(False, r.status_code, error_body="no Location header")
    return CallResult(True, 201, sdp_answer=r.text, call_id=call_id)


async def hangup(
    cfg: Settings, call_id: str, transport: httpx.AsyncBaseTransport | None = None
) -> int:
    """POST /v1/realtime/calls/{call_id}/hangup (research §B). Returns the HTTP status."""
    url = f"{cfg.openai_base_url.rstrip('/')}/realtime/calls/{call_id}/hangup"
    async with httpx.AsyncClient(transport=transport, timeout=CALL_TIMEOUT_S) as client:
        r = await client.post(url, headers={"Authorization": f"Bearer {cfg.openai_key}"})
    return r.status_code


def sideband_url(cfg: Settings, call_id: str) -> str:
    """wss://api.openai.com/v1/realtime?call_id=... (research §B), derived from OPENAI_BASE_URL."""
    base = cfg.openai_base_url.rstrip("/")
    base = (
        "wss://" + base.removeprefix("https://")
        if base.startswith("https://")
        else ("ws://" + base.removeprefix("http://"))
    )
    return f"{base}/realtime?call_id={call_id}"
