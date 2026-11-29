"""Lesson routes for a student session: text mode (UX-03), controls (UX-02), UI events (VOICE-07)
and browser timing samples (OBS-01). Voice calls start in app/routers/voice.py and then use the
same /control, /events and /metrics routes."""

import asyncio
import json
import uuid
from collections.abc import AsyncIterator
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.authz import Principal, load_lesson_session, load_student, require
from app.config import settings
from app.content.serve import supported_locales
from app.deps import get_db, get_redis
from app.grading.numbers import Lexicon, intent, language_request
from app.models import LessonSession
from app.ratelimit import throttle
from app.tutor import service
from app.tutor.engine import (
    ContentStep,
    Event,
    Hint,
    Next,
    Pause,
    Repeat,
    Resume,
    SetHinglish,
    StartTest,
    State,
    Stop,
    transition,
)
from app.tutor.service import View

router = APIRouter(
    prefix="/api/lessons", tags=["lessons"], dependencies=[Depends(throttle("lessons", 240))]
)
StudentP = Annotated[Principal, Depends(require("student"))]
Db = Annotated[AsyncSession, Depends(get_db)]
Rds = Annotated[Redis, Depends(get_redis)]
Action = Literal[
    "next", "pause", "resume", "repeat", "hint", "stop", "test", "ptt_on", "ptt_off", "hinglish"
]
SSE_KEEPALIVE_S = 15.0


class StartBody(BaseModel):
    lesson_id: str = Field(max_length=140)
    locale: str = Field(max_length=16)
    resume: bool = False
    kind: Literal["lesson", "revision"] = "lesson"
    return_to: str | None = Field(default=None, max_length=140)  # gap routing: come back here


class TurnBody(BaseModel):
    text: str = Field(min_length=1, max_length=service.MAX_ANSWER_CHARS)
    attempt_key: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")


class ControlBody(BaseModel):
    action: Action


class TurnResult(BaseModel):
    verdict: str | None = None
    misconception_tag: str | None = None
    next_action: str | None = None
    replayed: bool = False
    view: View


class Resumable(BaseModel):
    resumable: bool
    phase: str | None = None
    tutor_mode: str | None = None
    test_index: int | None = None


class Metrics(BaseModel):
    """Browser timing samples (ADR-0006 §4). Bounded so a client can't grow the row."""

    ttfa_ms: float | None = Field(default=None, ge=0, le=120_000)
    turn_latency_ms: list[float] = Field(default=[], max_length=50)


async def _student(db: AsyncSession, principal: Principal) -> Any:
    assert principal.student_id is not None
    return await load_student(db, principal, principal.student_id)


def _event(action: Action) -> Event:
    events: dict[str, Event] = {
        "next": Next(),
        "pause": Pause(),
        "resume": Resume(),
        "repeat": Repeat(),
        "hint": Hint(),
        "stop": Stop(reason="child_requested"),
        "test": StartTest(),
        "hinglish": SetHinglish(),
    }
    return events[action]


async def control_session(
    db: AsyncSession, redis: Redis, sess: LessonSession, action: Action
) -> View:
    if action == "hinglish" and (
        sess.mode != "voice" or sess.status != "active"
        or State.model_validate(sess.state).mode == "ASSESSMENT"
    ):
        raise HTTPException(409, "Start or resume a voice lesson to use Hinglish explanations")
    if action in ("ptt_on", "ptt_off"):  # UX-03: a voice setting, not a lesson event
        if sess.mode == "voice":
            await redis.publish(f"voice:{sess.id}:cmd", json.dumps({"action": action}))
        return service.view(sess, [])
    try:
        v = await service.apply(db, redis, sess, _event(action))
    except service.Conflict as exc:
        raise HTTPException(409, "The lesson changed; reload it") from exc
    if sess.mode == "voice":
        # ADR-0006 §3: the worker holding this call tells the model what the engine decided.
        cmd = {"action": action, "view": v.model_dump(mode="json")}
        await redis.publish(f"voice:{sess.id}:cmd", json.dumps(cmd, ensure_ascii=False))
    return v


@router.post("", status_code=201)
async def start_lesson(body: StartBody, principal: StudentP, db: Db, redis: Rds) -> View:
    student = await _student(db, principal)
    if body.locale not in await supported_locales(db):
        raise HTTPException(422, {"error": "unsupported_locale"})
    try:
        return await service.start(
            db,
            redis,
            student,
            body.lesson_id,
            body.locale,
            "text",
            body.resume,
            kind=body.kind,
            return_to=body.return_to,
        )
    except service.NotFound as exc:
        raise HTTPException(404, "Not found") from exc


@router.get("/resumable/{lesson_id}")
async def resumable(lesson_id: str, principal: StudentP, db: Db) -> Resumable:
    student = await _student(db, principal)
    try:
        await service.lesson_for(db, student, lesson_id)
    except service.NotFound as exc:
        raise HTTPException(404, "Not found") from exc
    prev = await service.resumable(db, student, lesson_id)
    if prev is None:
        return Resumable(resumable=False)
    st = State.model_validate(prev.state)
    return Resumable(
        resumable=True,
        phase=st.resume_phase,
        tutor_mode=st.mode,
        test_index=st.test_index if st.mode == "ASSESSMENT" else None,
    )


@router.get("/{session_id}")
async def get_lesson(session_id: uuid.UUID, principal: StudentP, db: Db) -> View:
    sess = await load_lesson_session(db, principal, session_id)
    _, effects = transition(State.model_validate(sess.state), Repeat())
    return service.view(sess, await service.render(db, sess, effects))


@router.post("/{session_id}/turn")
async def turn(
    session_id: uuid.UUID, body: TurnBody, principal: StudentP, db: Db, redis: Rds
) -> TurnResult:
    """A typed turn: an intent (bas karo, test lo, hint, phir se) or an answer."""
    sess = await load_lesson_session(db, principal, session_id)
    state = State.model_validate(sess.state)
    lex = Lexicon.from_packs((await service.packs(db)).values())
    target = language_request(body.text, lex)
    if target is not None:  # "Hindi mein samjhao" (SCN-LANG-01/02)
        switched = await service.switch_locale(db, redis, sess, target)
        if switched.switched and sess.mode == "voice":
            await redis.publish(
                f"voice:{sess.id}:cmd",
                json.dumps(
                    {"action": "locale", "view": switched.view.model_dump(mode="json")},
                    ensure_ascii=False,
                ),
            )
        return TurnResult(view=switched.view)
    said = intent(body.text, lex)
    if said is not None:
        return TurnResult(view=await control_session(db, redis, sess, said))
    replay = await service.attempt_exists(db, sess, body.attempt_key)
    if not replay and state.awaiting not in ("answer", "reasoning", "confirmation"):
        # SAFE-05: free text that is not an answer gets the authored deflection.
        msg = await service.say_only(db, sess, "deflection")
        return TurnResult(view=service.view(sess, msg))
    try:
        r = await service.answer(
            db, redis, settings, sess, text=body.text, attempt_key=body.attempt_key, source="typed"
        )
    except service.Conflict as exc:
        raise HTTPException(409, "The lesson changed; reload it") from exc
    if sess.mode == "voice" and not r.replayed:
        await redis.publish(f"voice:{sess.id}:cmd", json.dumps({
            "action": "typed_answer", "view": r.view.model_dump(mode="json")
        }, ensure_ascii=False))
    return TurnResult(
        verdict=r.verdict,
        misconception_tag=r.misconception_tag,
        next_action=r.next_action,
        replayed=r.replayed,
        view=r.view,
    )


@router.post("/{session_id}/control")
async def control(
    session_id: uuid.UUID, body: ControlBody, principal: StudentP, db: Db, redis: Rds
) -> View:
    sess = await load_lesson_session(db, principal, session_id)
    return await control_session(db, redis, sess, body.action)


class LocaleBody(BaseModel):
    locale: str = Field(max_length=16)


@router.post("/{session_id}/locale")
async def change_locale(
    session_id: uuid.UUID, body: LocaleBody, principal: StudentP, db: Db, redis: Rds
) -> service.LocaleResult:
    """The on-screen language toggle: an explicit request (LANG-04), same as saying it."""
    sess = await load_lesson_session(db, principal, session_id)
    r = await service.switch_locale(db, redis, sess, body.locale)
    if r.switched and sess.mode == "voice":
        await redis.publish(
            f"voice:{sess.id}:cmd",
            json.dumps(
                {"action": "locale", "view": r.view.model_dump(mode="json")}, ensure_ascii=False
            ),
        )
    return r


class DoubtBody(BaseModel):
    text: str = Field(min_length=1, max_length=300)


@router.post("/{session_id}/doubt")
async def ask_doubt(
    session_id: uuid.UUID, body: DoubtBody, principal: StudentP, db: Db, redis: Rds
) -> service.DoubtResult:
    """SCN-SCI-01 in text mode: answered only from served lesson content (ADR-0008)."""
    sess = await load_lesson_session(db, principal, session_id)
    try:
        result = await service.doubt(db, redis, settings, sess, body.text)
    except service.Conflict as exc:
        raise HTTPException(409, "The lesson changed; reload it") from exc
    if sess.mode == "voice":
        await redis.publish(f"voice:{sess.id}:cmd", json.dumps({
            "action": "typed_question", "view": result.view.model_dump(mode="json")
        }, ensure_ascii=False))
    return result


class StepBody(BaseModel):
    block_id: str = Field(max_length=160)
    step_index: int = Field(ge=0, le=100)


@router.post("/{session_id}/step")
async def content_step(
    session_id: uuid.UUID, body: StepBody, principal: StudentP, db: Db, redis: Rds
) -> View:
    """Text-mode twin of the set_authored_content_step tool: the same engine event (UX-01)."""
    sess = await load_lesson_session(db, principal, session_id)
    event = ContentStep(block_id=body.block_id, step_index=body.step_index)
    _, effects = transition(State.model_validate(sess.state), event)
    if effects and all(e["type"] == "rejected" for e in effects):
        raise HTTPException(422, {"error": effects[0]["reason"]})
    try:
        return await service.apply(db, redis, sess, event)
    except service.Conflict as exc:
        raise HTTPException(409, "The lesson changed; reload it") from exc


@router.get("/{session_id}/material")
async def lesson_material(
    session_id: uuid.UUID, principal: StudentP, db: Db
) -> list[service.Block]:
    sess = await load_lesson_session(db, principal, session_id)
    return await service.material(db, sess)


@router.post("/{session_id}/metrics", status_code=204)
async def metrics(session_id: uuid.UUID, body: Metrics, principal: StudentP, db: Db) -> None:
    sess = await load_lesson_session(db, principal, session_id)
    sess.metrics = with_timing(sess.metrics, body)
    await db.commit()


def with_timing(metrics: dict[str, Any], body: Metrics) -> dict[str, Any]:
    """OBS-01: first time-to-first-audio, and the last 200 turn latencies."""
    m = dict(metrics or {})
    if body.ttfa_ms is not None and "ttfa_ms" not in m:
        m["ttfa_ms"] = body.ttfa_ms
    m["turn_latency_ms"] = (list(m.get("turn_latency_ms", [])) + body.turn_latency_ms)[-200:]
    return m


@router.get("/{session_id}/events")
async def events(
    session_id: uuid.UUID, principal: StudentP, db: Db, redis: Rds
) -> StreamingResponse:
    """VOICE-07: Server-Sent Events from Redis pub/sub `lesson:{id}:events` (ENG-08 envelope)."""
    sess = await load_lesson_session(db, principal, session_id)
    return sse(redis, f"lesson:{sess.id}:events")


def sse(redis: Redis, channel: str) -> StreamingResponse:
    """Relay one Redis pub/sub channel as Server-Sent Events (also app/routers/parent.py)."""

    async def stream() -> AsyncIterator[str]:
        pubsub = redis.pubsub()
        await pubsub.subscribe(channel)
        try:
            yield ": connected\n\n"
            while True:
                msg = await pubsub.get_message(
                    ignore_subscribe_messages=True, timeout=SSE_KEEPALIVE_S
                )
                if msg is None:
                    yield ": keepalive\n\n"
                    continue
                data = msg["data"].decode() if isinstance(msg["data"], bytes) else msg["data"]
                yield f"data: {data}\n\n"
        except asyncio.CancelledError:
            raise
        finally:
            await pubsub.unsubscribe(channel)
            await pubsub.aclose()  # type: ignore[no-untyped-call]  # redis-py stub gap

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
