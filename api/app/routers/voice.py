"""POST /api/voice/session (VOICE-02/03, DEP-03, SAFE-04).

The browser sends its SDP offer; the server authorizes the student, builds the session config
(student tools only), relays it to POST /v1/realtime/calls with the server key, stores the
provider call_id (never returned) and queues the sideband attach for the worker.
"""

import json
import logging
import uuid
from typing import Annotated, Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.authz import Principal, load_lesson_session, load_student, require
from app.config import settings
from app.content.serve import supported_locales
from app.deps import get_db, get_redis
from app.health import voice_status
from app.tutor import service
from app.tutor.engine import State, Stop
from app.voice import realtime

log = logging.getLogger("app.voice")
router = APIRouter(prefix="/api/voice", tags=["voice"])
StudentP = Annotated[Principal, Depends(require("student"))]
Db = Annotated[AsyncSession, Depends(get_db)]
Rds = Annotated[Redis, Depends(get_redis)]

ATTACH_QUEUE = "voice:attach"  # read by app/worker.py
SESSIONS_PER_HOUR = 10  # ponytail: fixed per-student limit; make it configurable if it bites
VOICE_BUSY = "Voice is busy right now. Please try again in a minute, or use text mode."
VOICE_ACCOUNT_LIMIT = (
    "Voice is unavailable right now (provider account limit). Please use text mode."
)


class VoiceSessionBody(BaseModel):
    sdp: str = Field(min_length=10, max_length=20_000)
    purpose: Literal["student_lesson", "parent_assistant"]
    lesson_id: str = Field(max_length=140)
    locale: str = Field(max_length=16)
    resume: bool = False


class VoiceSession(BaseModel):
    sdp_answer: str
    voice_session_id: uuid.UUID
    view: service.View


def unavailable() -> str | None:
    status = voice_status(settings.openai_key, settings.openai_realtime_model)
    return None if status.configured else f"Voice unavailable: {status.reason}"


@router.post("/session", status_code=201)
async def create_voice_session(
    body: VoiceSessionBody, principal: StudentP, db: Db, redis: Rds
) -> VoiceSession:
    if (reason := unavailable()) is not None:
        raise HTTPException(503, {"error": "voice_unavailable", "message": reason})
    if body.purpose != "student_lesson":  # parent assistant is Phase 6 (PARENT-01)
        raise HTTPException(422, {"error": "purpose_not_available", "message": body.purpose})
    assert principal.student_id is not None
    student = await load_student(db, principal, principal.student_id)
    if body.locale not in await supported_locales(db):
        raise HTTPException(422, {"error": "unsupported_locale"})
    rate_key = f"student:{student.id}:voice:sessions"
    count = await redis.incr(rate_key)
    if count == 1:
        await redis.expire(rate_key, 3600)
    if count > SESSIONS_PER_HOUR:
        raise HTTPException(
            429,
            {
                "error": "too_many_voice_sessions",
                "message": "Too many voice lessons this hour. Use text mode.",
            },
        )
    try:
        v = await service.start(
            db, redis, student, body.lesson_id, body.locale, "voice", body.resume
        )
    except service.NotFound as exc:
        raise HTTPException(404, "Not found") from exc
    sess = await load_lesson_session(db, principal, v.session_id)
    state = State.model_validate(sess.state)
    deflection = service.ui_text(await service.packs(db), state.locale, "deflection")
    config = realtime.session_config(settings, state.locale, state.mode, deflection)
    try:
        call = await realtime.create_call(
            settings, body.sdp, config, realtime.safety_identifier(settings, str(student.id))
        )
    except httpx.HTTPError as exc:
        call = realtime.CallResult(False, 502, error_body=type(exc).__name__)
    if not call.ok:
        log.warning(
            "realtime call rejected",
            extra={"session_id": str(sess.id), "status": call.status, "body": call.error_body},
        )
        await service.apply(db, redis, sess, Stop(reason="error"))
        if call.needs_action:  # quota/billing: say so honestly, never retry
            raise HTTPException(
                503,
                {
                    "error": "voice_unavailable",
                    "message": VOICE_ACCOUNT_LIMIT,
                },
            )
        if call.status in (429, 503):  # REL-05: still busy after backing off
            raise HTTPException(
                503,
                {
                    "error": "voice_busy",
                    "message": VOICE_BUSY,
                },
            )
        raise HTTPException(
            502,
            {
                "error": "provider_rejected_call",
                "message": f"The voice service refused the call (HTTP {call.status}). "
                "Try again, or use text mode.",
            },
        )
    sess.call_id = call.call_id
    await db.commit()
    await redis.rpush(
        ATTACH_QUEUE, json.dumps({"session_id": str(sess.id), "call_id": call.call_id})
    )
    return VoiceSession(sdp_answer=call.sdp_answer, voice_session_id=sess.id, view=v)
