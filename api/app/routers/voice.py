"""POST /api/voice/session (VOICE-02/03, DEP-03, SAFE-04, PARENT-01).

The browser sends its SDP offer; the server authorizes the caller for the purpose (a student for
`student_lesson`, a guardian for `parent_assistant`), builds that purpose's session config (its
own instructions and only its own tools), relays it to POST /v1/realtime/calls with the server
key, stores the provider call_id (never returned) and queues the sideband attach for the worker.
"""

import json
import logging
import uuid
from datetime import UTC, datetime
from typing import Annotated, Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app import parent_tools
from app.authz import (
    Principal,
    family_id_of,
    load_lesson_session,
    load_parent_session,
    load_student,
    require,
)
from app.config import settings
from app.content.serve import supported_locales
from app.deps import get_db, get_redis
from app.health import WORKER_HEARTBEAT_KEY, voice_status
from app.models import ParentSession
from app.ratelimit import hit, throttle
from app.routers.lessons import Metrics, with_timing
from app.tutor import service
from app.tutor.engine import SetHinglish, State, Stop
from app.tutor.tools import tool_definitions
from app.voice import realtime
from app.voice.allowance import voice_allowance

log = logging.getLogger("app.voice")
router = APIRouter(
    prefix="/api/voice", tags=["voice"], dependencies=[Depends(throttle("voice", 30))]
)
Caller = Annotated[Principal, Depends(require("student", "guardian"))]
GuardianP = Annotated[Principal, Depends(require("guardian"))]
Db = Annotated[AsyncSession, Depends(get_db)]
Rds = Annotated[Redis, Depends(get_redis)]

ATTACH_QUEUE = "voice:attach"  # read by app/worker.py
SESSIONS_PER_HOUR = 10  # ponytail: fixed per-caller limit; make it configurable if it bites
VOICE_BUSY = "Voice is busy right now. Please try again in a minute, or use text mode."
VOICE_ACCOUNT_LIMIT = (
    "Voice is unavailable right now (provider account limit). Please use text mode."
)


class VoiceSessionBody(BaseModel):
    sdp: str = Field(min_length=10, max_length=20_000)
    purpose: Literal["student_lesson", "parent_assistant"]
    lesson_id: str | None = Field(default=None, max_length=140)  # student_lesson only
    locale: str = Field(max_length=16)
    resume: bool = False
    explanation_style: Literal["default", "hinglish"] | None = None
    explanation_only: bool = False
    kind: Literal["lesson", "revision"] = "lesson"
    return_to: str | None = Field(default=None, max_length=140)


class VoiceSession(BaseModel):
    sdp_answer: str
    voice_session_id: uuid.UUID
    view: service.View | None = None  # student_lesson only


def unavailable() -> str | None:
    status = voice_status(settings.openai_key, settings.openai_realtime_model)
    return None if status.configured else f"Voice unavailable: {status.reason}"


async def rate_limit(redis: Redis, key: str, message: str) -> None:
    try:
        await hit(redis, key, SESSIONS_PER_HOUR, 3600, message)
    except HTTPException as exc:
        raise HTTPException(429, {"error": "too_many_voice_sessions", "message": message}) from exc


def call_failed(call: realtime.CallResult) -> HTTPException:
    if call.needs_action:  # quota/billing: say so honestly, never retry
        return HTTPException(503, {"error": "voice_unavailable", "message": VOICE_ACCOUNT_LIMIT})
    if call.status in (429, 503):  # REL-05: still busy after backing off
        return HTTPException(503, {"error": "voice_busy", "message": VOICE_BUSY})
    return HTTPException(
        502,
        {
            "error": "provider_rejected_call",
            "message": f"The voice service refused the call (HTTP {call.status}). "
            "Try again, or use text mode.",
        },
    )


async def place_call(config: dict[str, object], sdp: str, user_id: str) -> realtime.CallResult:
    try:
        return await realtime.create_call(
            settings, sdp, config, realtime.safety_identifier(settings, user_id)
        )
    except httpx.HTTPError as exc:
        return realtime.CallResult(False, 502, error_body=type(exc).__name__)


@router.post("/session", status_code=201)
async def create_voice_session(
    body: VoiceSessionBody, principal: Caller, db: Db, redis: Rds
) -> VoiceSession:
    if (reason := unavailable()) is not None:
        raise HTTPException(503, {"error": "voice_unavailable", "message": reason})
    if settings.is_production and not await redis.exists(WORKER_HEARTBEAT_KEY):
        raise HTTPException(
            503,
            {
                "error": "voice_worker_unavailable",
                "message": (
                    "Voice is not running right now. Please use text study or try again later."
                ),
            },
        )
    wanted = "student" if body.purpose == "student_lesson" else "guardian"
    if principal.role != wanted:  # PARENT-01: each purpose has its own caller
        raise HTTPException(403, {"error": "purpose_not_allowed", "message": body.purpose})
    if body.locale not in await supported_locales(db):
        raise HTTPException(422, {"error": "unsupported_locale"})
    if body.purpose == "parent_assistant":
        return await parent_session(body, principal, db, redis)
    if body.lesson_id is None:
        raise HTTPException(422, {"error": "lesson_id_required"})
    assert principal.student_id is not None
    student = await load_student(db, principal, principal.student_id)
    await rate_limit(
        redis,
        f"student:{student.id}:voice:sessions",
        "Too many voice lessons this hour. Use text mode.",
    )
    try:
        v = await service.start(
            db,
            redis,
            student,
            body.lesson_id,
            body.locale,
            "voice",
            body.resume and not body.explanation_only,
            kind=body.kind,
            return_to=body.return_to,
            explanation_only=body.explanation_only,
        )
    except service.NotFound as exc:
        raise HTTPException(404, "Not found") from exc
    sess = await load_lesson_session(db, principal, v.session_id)
    state = State.model_validate(sess.state)
    if body.explanation_style == "hinglish":
        if state.mode == "ASSESSMENT":
            raise HTTPException(409, "Hinglish explanations are unavailable during a chapter test")
        # Set the style before creating the OpenAI call, so its very first response uses it.
        v = await service.apply(db, redis, sess, SetHinglish())
        state = State.model_validate(sess.state)
    deflection = service.ui_text(await service.packs(db), state.locale, "deflection")
    config = realtime.session_config(
        settings,
        realtime.instructions(state.locale, state.mode, deflection, state.explanation_style),
        tool_definitions("student_lesson"),
    )
    if state.explanation_only:
        config["instructions"] = str(config["instructions"]) + "\n\n" + realtime.EXPLANATION_ONLY
    async with voice_allowance(redis, settings, family_id_of(principal), sess.id):
        call = await place_call(config, body.sdp, str(student.id))
        if not call.ok:
            log.warning(
                "realtime call rejected",
                extra={
                    "session_id": str(sess.id),
                    "status": call.status,
                    "code": realtime.error_code(call.error_body),
                },
            )
            await service.apply(db, redis, sess, Stop(reason="error"))
            raise call_failed(call)
        sess.call_id = call.call_id
        await db.commit()
        await redis.rpush(
            ATTACH_QUEUE, json.dumps({"session_id": str(sess.id), "call_id": call.call_id})
        )
        return VoiceSession(sdp_answer=call.sdp_answer, voice_session_id=sess.id, view=v)


async def parent_session(
    body: VoiceSessionBody, principal: Principal, db: AsyncSession, redis: Redis
) -> VoiceSession:
    """PARENT-01: a guardian's assistant call with the parent tools only."""
    assert principal.user_id is not None
    await rate_limit(
        redis, f"guardian:{principal.user_id}:voice:sessions", "Too many voice sessions this hour."
    )
    sess = ParentSession(
        family_id=family_id_of(principal), guardian_user_id=principal.user_id, locale=body.locale
    )
    db.add(sess)
    await db.flush()
    config = realtime.session_config(
        settings, await parent_tools.instructions(db, sess), parent_tools.tool_definitions()
    )
    async with voice_allowance(redis, settings, family_id_of(principal), sess.id):
        call = await place_call(config, body.sdp, str(principal.user_id))
        if not call.ok:
            log.warning(
                "realtime call rejected",
                extra={
                    "session_id": str(sess.id),
                    "status": call.status,
                    "code": realtime.error_code(call.error_body),
                },
            )
            sess.status, sess.ended_at = "ended", datetime.now(UTC)
            await db.commit()
            raise call_failed(call)
        sess.call_id = call.call_id
        await db.commit()
        await redis.rpush(
            ATTACH_QUEUE,
            json.dumps(
                {"session_id": str(sess.id), "call_id": call.call_id, "purpose": body.purpose}
            ),
        )
        return VoiceSession(sdp_answer=call.sdp_answer, voice_session_id=sess.id)


@router.post("/parent/{session_id}/stop", status_code=204)
async def stop_parent_session(
    session_id: uuid.UUID, principal: GuardianP, db: Db, redis: Rds
) -> None:
    """The guardian pressed End: the worker hangs up the call."""
    sess = await load_parent_session(db, principal, session_id)
    await redis.publish(f"voice:{sess.id}:cmd", json.dumps({"action": "stop"}))


@router.post("/parent/{session_id}/metrics", status_code=204)
async def parent_metrics(
    session_id: uuid.UUID, body: Metrics, principal: GuardianP, db: Db
) -> None:
    """OBS-01 browser timing for the parent assistant (same shape as lessons)."""
    sess = await load_parent_session(db, principal, session_id)
    sess.metrics = with_timing(sess.metrics, body)
    await db.commit()
