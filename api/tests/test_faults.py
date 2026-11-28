"""Phase 5 fault injection (REL-05/06/07, ADR-0009) against the test-only fake Realtime server:
sideband drops with and without re-attach, replayed events, and what the browser is told."""

import asyncio
import json
import uuid
from typing import Any

import httpx
from pydantic import SecretStr
from sqlalchemy import select

from app.config import settings
from app.deps import SessionLocal, redis_client
from app.models import Attempt, LessonSession, Student
from app.tutor import service
from app.voice.sideband import CallRunner
from tests.conftest import NewClient
from tests.fake_realtime import FakeRealtime, load
from tests.roles import as_student

LESSON = "math.c6.fractions.o3-add-unlike.lesson"


async def voice_session(new_client: NewClient) -> tuple[uuid.UUID, str]:
    _, child = await as_student(new_client)
    call_id = f"rtc_{uuid.uuid4().hex[:10]}"
    async with SessionLocal() as db:
        student = await db.get(Student, uuid.UUID(child))
        assert student is not None
        v = await service.start(db, redis_client, student, LESSON, "en-IN", "voice", False)
        sess = await db.get(LessonSession, v.session_id)
        assert sess is not None
        sess.call_id = call_id
        await db.commit()
    return v.session_id, call_id


async def run_with_statuses(
    scripts: list[list[dict[str, Any]]],
    sid: uuid.UUID,
    call_id: str,
    recovery_s: int = 10,
    transport: httpx.MockTransport | None = None,
) -> tuple[FakeRealtime, str, list[str]]:
    statuses: list[str] = []
    pubsub = redis_client.pubsub()
    await pubsub.subscribe(f"lesson:{sid}:events")

    async def listen() -> None:
        while True:
            msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
            if msg:
                data = json.loads(msg["data"])
                if data.get("type") == "voice_status":
                    statuses.append(data["status"])

    listener = asyncio.create_task(listen())
    async with FakeRealtime(scripts) as fake:
        cfg = settings.model_copy(
            update={
                "openai_base_url": f"http://127.0.0.1:{fake.port}/v1",
                "openai_api_key": SecretStr("sk-test-not-real"),
                "openai_realtime_model": "gpt-realtime-2.1",
                "voice_sideband_recovery_seconds": recovery_s,
            }
        )
        runner = CallRunner(cfg, redis_client, SessionLocal, sid, call_id, http_transport=transport)
        outcome = await asyncio.wait_for(runner.run(), 60)
    await asyncio.sleep(0.3)
    listener.cancel()
    await pubsub.aclose()  # type: ignore[no-untyped-call]
    return fake, outcome, statuses


async def attempts(sid: uuid.UUID) -> list[Attempt]:
    async with SessionLocal() as db:
        return list(await db.scalars(select(Attempt).where(Attempt.session_id == sid)))


async def test_drop_then_reattach_continues_without_duplicate_grades(new_client: NewClient) -> None:
    sid, call_id = await voice_session(new_client)
    fake, outcome, statuses = await run_with_statuses(
        [load("drop_part1"), load("drop_part2_replay")], sid, call_id
    )
    assert outcome == "closed" and fake.connections == 2
    assert statuses[:2] == ["reconnecting", "restored"]
    assert len(await attempts(sid)) == 1  # the replayed transcript and tool call graded once
    outs = fake.outputs()
    assert [o.get("verdict") for o in outs if "verdict" in o] == [
        "incorrect"
    ]  # call_2 answered once
    async with SessionLocal() as db:
        row = await db.get(LessonSession, sid)
        assert row is not None and row.metrics["reconnects"] == 1


async def test_drop_without_reattach_ends_gracefully_and_is_resumable(
    new_client: NewClient,
) -> None:
    sid, call_id = await voice_session(new_client)
    hangups: list[str] = []

    def handle(request: httpx.Request) -> httpx.Response:
        hangups.append(request.url.path)
        return httpx.Response(200)

    _, outcome, statuses = await run_with_statuses(
        [load("drop_only")], sid, call_id, recovery_s=1, transport=httpx.MockTransport(handle)
    )
    assert outcome == "lost"
    assert statuses[0] == "reconnecting" and statuses[-1] == "lost"
    assert hangups == [f"/v1/realtime/calls/{call_id}/hangup"]
    async with SessionLocal() as db:
        row = await db.get(LessonSession, sid)
        assert row is not None and row.status == "ended"
        assert row.state["resume_phase"] == "DIAGNOSTIC"  # the checkpoint holds the question
        student = await db.get(Student, row.student_id)
        assert student is not None
        assert (await service.resumable(db, student, LESSON)) is not None


async def test_new_call_after_webrtc_failure_restores_checkpoint_without_regrading(
    new_client: NewClient,
) -> None:
    """REL-07: the browser starts a new call with resume=true; grades are never duplicated."""
    sid, call_id = await voice_session(new_client)
    await run_with_statuses(
        [load("drop_part1")],
        sid,
        call_id,
        recovery_s=1,
        transport=httpx.MockTransport(lambda r: httpx.Response(200)),
    )
    async with SessionLocal() as db:
        row = await db.get(LessonSession, sid)
        assert row is not None
        student = await db.get(Student, row.student_id)
        assert student is not None
        v = await service.start(db, redis_client, student, LESSON, "en-IN", "voice", True)
    assert v.phase == "REMEDIATE"  # where the graded "two sixths" left the lesson
    assert len(await attempts(sid)) == 1 and await attempts(v.session_id) == []
