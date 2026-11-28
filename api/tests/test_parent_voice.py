"""SCN-PARENT-01, SCN-PARENT-02, RPT-02, RPT-03 and PARENT-01 on the sideband, against the
test-only fake Realtime server (documented GA event shapes, docs/research/openai-realtime.md)."""

import asyncio
import json
import uuid
from datetime import UTC, datetime
from typing import Any

from httpx import AsyncClient
from redis.asyncio.client import PubSub
from sqlalchemy import select

from app.deps import SessionLocal, redis_client
from app.models import AuditLog, ParentSession, SchedulePreview, Student
from app.schedule import as_dict, current, slot_in
from app.voice.sideband import ParentCallRunner
from tests.conftest import NewClient, add_child, csrf, signup_guardian
from tests.fake_realtime import FakeRealtime
from tests.test_report import attempt, lesson_session, questions
from tests.test_sideband import cfg

SLOTS = [
    {"weekday": 0, "start": "17:00", "duration_min": 30, "subject": "mathematics"},
    {"weekday": 2, "start": "17:00", "duration_min": 30, "subject": "science"},
]
_events = iter(range(1, 10_000))


def ev(kind: str, **fields: Any) -> dict[str, Any]:
    return {"send": {"type": kind, "event_id": f"ev_{next(_events)}", **fields}}


def tool(name: str, args: dict[str, Any]) -> dict[str, Any]:
    n = next(_events)
    return ev(
        "response.function_call_arguments.done",
        response_id=f"resp_{n}",
        item_id=f"fc_{n}",
        output_index=0,
        call_id=f"call_{n}",
        name=name,
        arguments=json.dumps(args),
    )


def guardian_says(item: str, words: str) -> list[dict[str, Any]]:
    return [
        ev("input_audio_buffer.speech_started", audio_start_ms=1000, item_id=item),
        ev(
            "conversation.item.input_audio_transcription.completed",
            item_id=item,
            content_index=0,
            transcript=words,
            usage={"type": "duration", "seconds": 1},
        ),
    ]


def assistant_says(words: str) -> dict[str, Any]:
    n = next(_events)
    return ev(
        "response.output_audio_transcript.done",
        response_id=f"resp_{n}",
        item_id=f"item_a{n}",
        output_index=0,
        content_index=0,
        transcript=words,
    )


def expect(n: int) -> dict[str, Any]:
    return {"expect": "response.create", "count": n}


async def parent_call(new_client: NewClient) -> tuple[AsyncClient, uuid.UUID, uuid.UUID, str]:
    c = await new_client()
    await signup_guardian(c)
    child = uuid.UUID(await add_child(c, subjects=["mathematics", "science"]))
    assert (
        await c.put(f"/api/students/{child}/schedule", json=SLOTS, headers=csrf(c))
    ).status_code == 200
    call_id = f"rtc_{uuid.uuid4().hex[:12]}"
    async with SessionLocal() as db:
        student = await db.get(Student, child)
        assert student is not None
        from app.models import User

        user = await db.scalar(select(User).where(User.family_id == student.family_id))
        assert user is not None
        sess = ParentSession(
            family_id=student.family_id, guardian_user_id=user.id, locale="en-IN", call_id=call_id
        )
        db.add(sess)
        await db.commit()
        return c, child, sess.id, call_id


async def run(script: list[dict[str, Any]], sid: uuid.UUID, call_id: str) -> FakeRealtime:
    async with FakeRealtime(script) as fake:
        runner = ParentCallRunner(cfg(fake.port), redis_client, SessionLocal, sid, call_id)
        assert await asyncio.wait_for(runner.run(), 30) == "closed"
    return fake


async def listen(sid: uuid.UUID) -> PubSub:
    pubsub = redis_client.pubsub()
    await pubsub.subscribe(f"parent:{sid}:events")
    await pubsub.get_message(timeout=1)  # subscribe confirmation
    return pubsub


async def drain(pubsub: PubSub) -> list[dict[str, Any]]:
    out = []
    while (
        msg := await pubsub.get_message(ignore_subscribe_messages=True, timeout=0.2)
    ) is not None:
        out.append(json.loads(msg["data"]))
    await pubsub.aclose()  # type: ignore[no-untyped-call]
    return out


async def audits(sid: uuid.UUID, action: str) -> list[AuditLog]:
    async with SessionLocal() as db:
        return list(
            await db.scalars(
                select(AuditLog).where(AuditLog.action == action, AuditLog.entity_id == str(sid))
            )
        )


async def test_scn_parent_01_spoken_figures_match_the_report_and_the_dashboard(
    new_client: NewClient,
) -> None:
    c, child, sid, call_id = await parent_call(new_client)
    practice = await questions("practice_question")
    sess = await lesson_session(child, datetime(2026, 10, 10, 10, tzinfo=UTC))
    for q, verdict in zip(practice, ("correct", "correct", "incorrect"), strict=True):
        await attempt(child, sess, q, datetime(2026, 10, 10, 11, tzinfo=UTC), verdict)
    window = {"window_start": "2026-10-01", "window_end": "2026-10-31"}
    pubsub = await listen(sid)
    fake = await run(
        [
            expect(1),  # the assistant greets first
            *guardian_says("item_u1", "How did my child's Maths improve last month?"),
            tool("get_child_report", {"child_id": str(child), "subject": "mathematics", **window}),
            expect(2),
            assistant_says(
                "From 1 to 31 October, 2 of 3 checked maths answers were correct, that is 67%."
            ),
            assistant_says("She got 41 of 43 right."),  # not in the report: must be flagged
            {"sleep_ms": 300},
        ],
        sid,
        call_id,
    )
    voice = fake.outputs()[0]
    dashboard = (
        await c.get(
            f"/api/students/{child}/report",
            params={"subject": "mathematics", "start": "2026-10-01", "end": "2026-10-31"},
        )
    ).json()

    # RPT-02: the dashboard and the voice tool show the same figures.
    def pick(r: dict[str, Any]) -> dict[str, tuple[int, int, float | None]]:
        return {f["key"]: (f["numerator"], f["denominator"], f["value"]) for f in r["figures"]}

    assert pick(voice) == pick(dashboard)
    assert pick(voice)["score"] == (2, 3, 0.6667)
    assert all(
        {"numerator", "denominator", "window", "evidence_ids", "evidence_count"} <= set(f)
        for f in voice["figures"]
    )
    # RPT-03: the right sentence passes; the invented figures are flagged and audit-logged.
    flagged = await audits(sid, "report.spoken_figure_mismatch")
    assert [r.details["unmatched"] for r in flagged] == [["41", "43"]]
    assert {"type": "figure_mismatch", "unmatched": ["41", "43"]} in await drain(pubsub)
    async with SessionLocal() as db:
        row = await db.get(ParentSession, sid)
        assert row is not None and row.status == "ended"
        assert row.metrics["figure_checks"] == {"checked": 2, "mismatched": 1}
        assert "usage" in row.metrics


def confirm_last_preview(fake: FakeRealtime) -> dict[str, Any]:
    preview_id = next(o["preview_id"] for o in reversed(fake.outputs()) if "preview_id" in o)
    event: dict[str, Any] = tool("confirm_schedule_change", {"preview_id": preview_id})["send"]
    return event


def preview_script(child: uuid.UUID, reply: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        expect(1),
        *guardian_says("item_u1", "Move Wednesday Science to 7 PM."),
        tool(
            "preview_schedule_change",
            {
                "child_id": str(child),
                "change": {"op": "move", "subject": "science", "weekday": 2, "to_start": "19:00"},
            },
        ),
        expect(2),
        assistant_says(
            "Wednesday science moves from 17:00 to 19:00, that is 7 PM. Shall I save it?"
        ),
        *reply,
        {"make": confirm_last_preview},
        expect(3),
        {"sleep_ms": 200},
    ]


async def schedule_of(child: uuid.UUID) -> list[dict[str, Any]]:
    async with SessionLocal() as db:
        return [as_dict(slot_in(s)) for s in await current(db, child)]


async def test_scn_parent_02_preview_then_yes_saves(new_client: NewClient) -> None:
    _, child, sid, call_id = await parent_call(new_client)
    pubsub = await listen(sid)
    fake = await run(preview_script(child, guardian_says("item_u2", "Yes, confirm.")), sid, call_id)
    preview, confirmed = fake.outputs()
    assert preview["before"] == SLOTS and preview["added"] == [{**SLOTS[1], "start": "19:00"}]
    assert confirmed["saved"] is True
    assert await schedule_of(child) == [SLOTS[0], {**SLOTS[1], "start": "19:00"}]
    async with SessionLocal() as db:
        row = await db.get(SchedulePreview, uuid.UUID(preview["preview_id"]))
        assert row is not None and (row.status, row.confirmed_via) == ("confirmed", "voice")
    kinds = [e["type"] for e in await drain(pubsub)]
    assert kinds == ["preview", "preview_confirmed"]  # the dashboard card and its update
    assert (
        await audits(sid, "report.spoken_figure_mismatch") == []
    )  # 17:00/19:00/7 PM are tool figures


async def test_scn_parent_02_no_or_silence_changes_nothing(new_client: NewClient) -> None:
    for reply in (guardian_says("item_u2", "No, wait."), []):  # a "no", then no answer at all
        _, child, sid, call_id = await parent_call(new_client)
        fake = await run(preview_script(child, reply), sid, call_id)
        result = fake.outputs()[-1]
        assert result["saved"] is False and result["error"] == "unconfirmed"
        assert await schedule_of(child) == SLOTS


async def test_model_say_so_or_an_earlier_yes_is_not_confirmation(new_client: NewClient) -> None:
    """The guardian said "yes" BEFORE the preview existed; the model then confirms on its own."""
    _, child, sid, call_id = await parent_call(new_client)
    script = [
        expect(1),
        *guardian_says("item_u1", "yes"),
        tool(
            "preview_schedule_change",
            {
                "child_id": str(child),
                "change": {"op": "move", "subject": "science", "weekday": 2, "to_start": "19:00"},
            },
        ),
        expect(2),
        {"make": confirm_last_preview},
        expect(3),
    ]
    fake = await run(script, sid, call_id)
    assert fake.outputs()[-1]["error"] == "unconfirmed"
    assert await schedule_of(child) == SLOTS


async def test_figure_extraction_for_the_post_check() -> None:
    from fractions import Fraction

    from app.grading.numbers import Lexicon, figures
    from app.parent_tools import allowed_figures
    from app.tutor import service

    async with SessionLocal() as db:
        lex = Lexicon.from_packs((await service.packs(db)).values())
    table: dict[str, list[int | Fraction]] = {
        "2 of 3 answers were correct, that is 67%.": [2, 3, 67],
        "3 out of 5": [Fraction(3, 5)],
        "From 1 to 31 October 2026": [1, 31, 2026],
        "One child, and a schedule": [],  # words for 0-2 and articles are ordinary words
        "teen mein se do sahi": [3],  # "do" (2) is skipped as a word; "teen" (3) is a figure
        "७ बजे": [7],  # Devanagari digits
        "half of the material": [Fraction(1, 2)],
        "twenty five sessions": [25],
    }
    for text, expected in table.items():
        assert figures(text, lex) == [Fraction(x) for x in expected], text
    allowed = allowed_figures(
        [
            {
                "child_id": "11111111-2222-3333-4444-555555555555",
                "figures": [
                    {"numerator": 2, "denominator": 3, "percent": 67, "evidence_ids": ["99"]}
                ],
                "window": {"start": "2026-10-01", "end": "2026-10-31"},
                "after": [{"start": "19:00"}],
            }
        ]
    )
    assert {
        Fraction(2),
        Fraction(3),
        Fraction(67),
        Fraction(2, 3),
        Fraction(31),
        Fraction(7),
    } <= allowed
    assert Fraction(99) not in allowed and Fraction(55555) not in allowed  # ids are skipped
