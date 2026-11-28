"""Phase 5 audio-side robustness in the worker (REL-02/03/04, UX-03; ADR-0009), against the
test-only fake Realtime server."""

import asyncio
import json
import uuid
from typing import Any

from sqlalchemy import select

from app.deps import SessionLocal, redis_client
from app.models import Attempt, LessonSession
from app.voice.sideband import CallRunner
from tests.conftest import NewClient
from tests.fake_realtime import FakeRealtime, load
from tests.test_faults import run_with_statuses, voice_session
from tests.test_sideband import cfg


async def attempts(sid: uuid.UUID) -> list[Attempt]:
    async with SessionLocal() as db:
        return list(await db.scalars(select(Attempt).where(Attempt.session_id == sid)))


async def test_silence_prompt_then_auto_pause_with_checkpoint(new_client: NewClient) -> None:
    sid, call_id = await voice_session(new_client)
    async with FakeRealtime(load("silence")) as fake:
        c = cfg(fake.port, voice_silence_prompt_seconds=1, voice_silence_pause_seconds=2)
        await asyncio.wait_for(CallRunner(c, redis_client, SessionLocal, sid, call_id).run(), 30)
    prompt = fake.sent("response.create")[1]["response"]["instructions"]
    assert "Take your time." in prompt
    async with SessionLocal() as db:
        row = await db.get(LessonSession, sid)
        assert row is not None and (row.status, row.state["phase"]) == ("paused", "PAUSED")


async def test_low_confidence_transcript_is_asked_again_not_graded(new_client: NewClient) -> None:
    sid, call_id = await voice_session(new_client)
    fake, _, _ = await run_with_statuses([load("low_confidence")], sid, call_id)
    out = fake.outputs()[1]
    assert (out["verdict"], out["reason"]) == ("needs_confirmation", "low_confidence_transcript")
    assert out["say"] == ["Sorry, I couldn't hear that clearly. Could you say it again?"]
    assert await attempts(sid) == []


async def test_test_answer_counts_only_after_the_question_was_heard_in_full(
    new_client: NewClient,
) -> None:
    sid, call_id = await voice_session(new_client)
    fake, _, _ = await run_with_statuses([load("barge_in_test")], sid, call_id)
    rejected, accepted = fake.outputs()[1], fake.outputs()[2]
    assert rejected["error"] == "question_not_fully_delivered"
    assert accepted["verdict"] == "correct"
    assert [a.verdict for a in await attempts(sid)] == ["correct"]


async def test_push_to_talk_toggles_turn_detection(new_client: NewClient) -> None:
    sid, call_id = await voice_session(new_client)

    async def press() -> None:
        await asyncio.sleep(0.6)
        for action in ("ptt_on", "ptt_off"):
            await redis_client.publish(f"voice:{sid}:cmd", json.dumps({"action": action}))
            await asyncio.sleep(0.3)

    script: list[dict[str, Any]] = [
        {"send": {"type": "session.created", "event_id": "e", "session": {"type": "realtime"}}},
        {"expect": "session.update", "count": 2},
    ]
    pressing = asyncio.create_task(press())
    async with FakeRealtime(script) as fake:
        await asyncio.wait_for(
            CallRunner(cfg(fake.port), redis_client, SessionLocal, sid, call_id).run(), 30
        )
    await pressing
    on, off = (
        u["session"]["audio"]["input"]["turn_detection"] for u in fake.sent("session.update")
    )
    assert on is None and off["type"] == "server_vad"
