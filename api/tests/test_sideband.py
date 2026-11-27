"""Contract tests for the sideband worker (VOICE-05..08, ENG-02/05/06, OBS-01, SAFE-04) against a
test-only fake Realtime server replaying documented event sequences."""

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
from app.voice import cost
from app.voice.sideband import CallRunner, attach_loop
from tests.conftest import NewClient
from tests.fake_realtime import FakeRealtime, Q, load
from tests.roles import as_student

LESSON = "math.c6.fractions.o3-add-unlike.lesson"


async def voice_session(new_client: NewClient, locale: str = "en-IN") -> tuple[uuid.UUID, str]:
    _, child = await as_student(new_client)
    call_id = f"rtc_{uuid.uuid4().hex[:12]}"
    async with SessionLocal() as db:
        student = await db.get(Student, uuid.UUID(child))
        assert student is not None
        v = await service.start(db, redis_client, student, LESSON, locale, "voice", False)
        sess = await db.get(LessonSession, v.session_id)
        assert sess is not None
        sess.call_id = call_id
        await db.commit()
    return v.session_id, call_id


def cfg(port: int, **over: Any) -> Any:
    return settings.model_copy(
        update={
            "openai_base_url": f"http://127.0.0.1:{port}/v1",
            "openai_api_key": SecretStr("sk-test-not-real"),
            "openai_realtime_model": "gpt-realtime-2.1",
            **over,
        }
    )


async def run(script: str, sid: uuid.UUID, call_id: str, **over: Any) -> tuple[FakeRealtime, str]:
    async with FakeRealtime(load(script)) as fake:
        runner = CallRunner(cfg(fake.port, **over), redis_client, SessionLocal, sid, call_id)
        outcome = await asyncio.wait_for(runner.run(), 30)
    return fake, outcome


async def session_row(sid: uuid.UUID) -> LessonSession:
    async with SessionLocal() as db:
        row = await db.get(LessonSession, sid)
        assert row is not None
        return row


async def attempts(sid: uuid.UUID) -> list[Attempt]:
    async with SessionLocal() as db:
        return list(
            await db.scalars(
                select(Attempt).where(Attempt.session_id == sid).order_by(Attempt.created_at)
            )
        )


async def test_tool_dispatch_grades_the_transcript_and_records_usage(new_client: NewClient) -> None:
    sid, call_id = await voice_session(new_client)
    fake, _ = await run("math_01", sid, call_id)
    assert fake.request_path == f"/v1/realtime?call_id={call_id}"
    assert fake.auth == "Bearer sk-test-not-real"
    opening = fake.sent("response.create")[0]["response"]["instructions"]
    assert "Start now: call get_lesson_context" in opening  # the tutor speaks first
    first, second = fake.outputs()
    assert first["question_id"] == Q and first["awaiting"] == "answer"
    assert "What is 1/2 + 1/4?" in first["say"]
    assert (second["verdict"], second["misconception_tag"]) == ("incorrect", "added_denominators")
    assert second["feedback_block_id"] == "math.c6.fractions.o3-add-unlike.misc-added-denominators"
    rows = await attempts(sid)
    assert len(rows) == 1
    a = rows[0]
    assert (a.answer_source, a.answer_text, a.parsed["raw"]) == ("transcript", "Two sixths.", "2/6")
    assert a.attempt_key == f"item:item_u1:{Q}"  # derived from the transcript item, not the model
    m = (await session_row(sid)).metrics
    assert m["usage"]["input_audio"] == 1000 and m["usage"]["transcription_seconds"] == 2
    expected = cost.cost_usd(
        cost.pricing(settings.pricing_file),
        "gpt-realtime-2.1",
        settings.openai_transcribe_model,
        m["usage"],
    )
    # (1000*$32 + 200*$4 + 500*$64 + 50*$24) / 1M + 2 s * $0.0045/min, from config/pricing.yaml
    assert m["cost_usd"] == expected == 0.06615
    assert len(m["tool_rtt_ms"]) == 2


async def test_transcript_disagreeing_with_model_is_graded_and_confirmed(
    new_client: NewClient,
) -> None:
    sid, call_id = await voice_session(new_client)
    fake, _ = await run("mismatch", sid, call_id)
    _, ask, confirmed = fake.outputs()
    assert (ask["verdict"], ask["next_action"]) == ("needs_confirmation", "confirm")
    assert "Did you mean 2/6? Please say yes or no." in ask["say"]
    assert (confirmed["verdict"], confirmed["misconception_tag"]) == (
        "incorrect",
        "added_denominators",
    )
    rows = await attempts(sid)
    assert rows[0].evidence == {"model_paraphrase_disagreed": True}
    assert rows[1].evidence == {"confirmed": True} and rows[1].answer_text == "haan"


async def test_transcript_arriving_after_the_tool_call_is_awaited(new_client: NewClient) -> None:
    sid, call_id = await voice_session(new_client)
    fake, _ = await run("late_transcript", sid, call_id)
    assert fake.outputs()[1]["verdict"] == "correct"
    assert (await attempts(sid))[0].answer_text == "teen chauthai"


async def test_failed_transcription_is_never_graded(new_client: NewClient) -> None:
    sid, call_id = await voice_session(new_client)
    fake, _ = await run("transcription_failed", sid, call_id)
    out = fake.outputs()[1]
    assert (out["verdict"], out["next_action"]) == ("needs_confirmation", "ask_again")
    assert await attempts(sid) == []


async def test_duplicate_tool_calls_grade_once(new_client: NewClient) -> None:
    sid, call_id = await voice_session(new_client)
    fake, _ = await run("duplicate_call", sid, call_id)
    outs = fake.outputs()
    assert len(outs) == 3  # call_2 delivered twice -> answered once; call_3 is a new call
    assert outs[1]["verdict"] == "correct" and outs[2]["replayed"] is True
    assert len(await attempts(sid)) == 1


async def test_bas_karo_checkpoints_and_mode_switch_updates_session(new_client: NewClient) -> None:
    sid, call_id = await voice_session(new_client)
    fake, _ = await run("bas_karo", sid, call_id)
    updates = fake.sent("session.update")
    assert len(updates) == 1 and "Mode: ASSESSMENT" in updates[0]["session"]["instructions"]
    stop = fake.sent("response.create")[-1]
    assert "The child asked to stop" in stop["response"]["instructions"]
    row = await session_row(sid)
    assert row.status == "ended" and row.state["resume_phase"] == "ASSESS"
    async with SessionLocal() as db:
        student = await db.get(Student, row.student_id)
        assert student is not None
        assert (await service.resumable(db, student, LESSON)) is not None


async def test_on_screen_control_is_voiced_from_authored_text(new_client: NewClient) -> None:
    sid, call_id = await voice_session(new_client)

    async def press() -> None:
        await asyncio.sleep(0.5)
        async with SessionLocal() as db:
            sess = await db.get(LessonSession, sid)
            assert sess is not None
            from app.routers.lessons import control_session

            await control_session(db, redis_client, sess, "next")

    pressing = asyncio.create_task(press())
    fake, _ = await run("control", sid, call_id)
    await pressing
    instructions = fake.sent("response.create")[-1]["response"]["instructions"]
    assert "pressed 'next'" in instructions and "What is 1/2 + 1/4?" in instructions


async def test_lease_gives_one_owner_per_call(new_client: NewClient) -> None:
    sid, call_id = await voice_session(new_client)
    await redis_client.set(f"voice:lease:{call_id}", "someone-else", px=5000)
    runner = CallRunner(cfg(1), redis_client, SessionLocal, sid, call_id)
    assert await runner.run() == "lease_held"
    await redis_client.delete(f"voice:lease:{call_id}")


async def test_session_cap_ends_the_call_with_a_checkpoint(new_client: NewClient) -> None:
    sid, call_id = await voice_session(new_client)
    hangups: list[str] = []

    def handle(request: httpx.Request) -> httpx.Response:
        hangups.append(request.url.path)
        return httpx.Response(200)

    async with FakeRealtime(load("idle")) as fake:
        runner = CallRunner(
            cfg(fake.port, voice_max_session_minutes=0),
            redis_client,
            SessionLocal,
            sid,
            call_id,
            http_transport=httpx.MockTransport(handle),
        )
        await asyncio.wait_for(runner.run(), 30)
    assert hangups == [f"/v1/realtime/calls/{call_id}/hangup"]
    row = await session_row(sid)
    assert row.status == "ended" and row.state["resume_phase"] == "GREETING"
    assert await redis_client.get(f"voice:lease:{call_id}") is None  # released


async def test_attach_loop_picks_up_queued_calls(new_client: NewClient) -> None:
    sid, call_id = await voice_session(new_client)
    async with FakeRealtime(load("math_01")) as fake:
        stop = asyncio.Event()
        loop = asyncio.create_task(attach_loop(cfg(fake.port), redis_client, SessionLocal, stop))
        await redis_client.rpush(
            "voice:attach", json.dumps({"session_id": str(sid), "call_id": call_id})
        )
        for _ in range(100):
            if len(fake.outputs()) == 2:
                break
            await asyncio.sleep(0.1)
        stop.set()
        await asyncio.wait_for(loop, 5)
    assert len(fake.outputs()) == 2


async def test_content_step_tool_moves_highlight_through_the_engine(new_client: NewClient) -> None:
    from app.tutor import tools

    sid, _ = await voice_session(new_client)
    ex = "math.c6.fractions.o3-add-unlike.example-1"

    async def call(name: str, args: dict[str, Any], text: str | None = None) -> dict[str, Any]:
        tr = tools.Transcript(uuid.uuid4().hex, text) if text else None
        async with SessionLocal() as db:
            return await tools.dispatch(
                db, redis_client, settings, sid, "student_lesson", name, json.dumps(args), tr
            )

    await call("get_next_question", {"purpose": "diagnostic"})
    await call("evaluate_answer", {"question_id": Q, "attempt_key": "k"}, "two sixths")
    ok = await call("set_authored_content_step", {"block_id": ex, "step_index": 1})
    assert ok["ack"] is True
    assert (await session_row(sid)).state["content_step"] == 1
    bad = await call("set_authored_content_step", {"block_id": ex, "step_index": 7})
    assert bad["error"] == "step_out_of_range"
