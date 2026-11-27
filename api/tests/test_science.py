"""Phase 4 Science (ADR-0008): SCN-SCI-01 doubts answered only from served content, the gap
log, the real-life prediction question, and the voice tool."""

import json
import uuid
from typing import Any

import pytest
from httpx import AsyncClient
from pydantic import SecretStr
from sqlalchemy import select

from app.config import settings
from app.deps import SessionLocal, redis_client
from app.models import Attempt, DoubtGap, LessonSession, Student
from app.tutor import service, tools
from tests.conftest import NewClient, add_child, csrf, signup_guardian

S1 = "science.c6.water.s1-what-is-evaporation"


@pytest.fixture(autouse=True)
def no_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "openai_api_key", SecretStr(""))


async def science_student(new_client: NewClient, locale: str = "en-IN") -> tuple[AsyncClient, str]:
    c = await new_client()
    await signup_guardian(c)
    child = await add_child(
        c, subjects=["mathematics", "english", "science"], preferred_locale=locale
    )
    assert (await c.post(f"/api/students/{child}/session", headers=csrf(c))).status_code == 201
    return c, child


async def start(c: AsyncClient, locale: str = "en-IN") -> str:
    r = await c.post(
        "/api/lessons", json={"lesson_id": f"{S1}.lesson", "locale": locale}, headers=csrf(c)
    )
    assert r.status_code == 201, r.text
    sid: str = r.json()["session_id"]
    await c.post(f"/api/lessons/{sid}/control", json={"action": "next"}, headers=csrf(c))
    return sid


async def ask(c: AsyncClient, sid: str, text: str) -> dict[str, Any]:
    r = await c.post(f"/api/lessons/{sid}/doubt", json={"text": text}, headers=csrf(c))
    assert r.status_code == 200, r.text
    body: dict[str, Any] = r.json()
    return body


async def gaps(student: str) -> list[DoubtGap]:
    async with SessionLocal() as db:
        return list(
            await db.scalars(select(DoubtGap).where(DoubtGap.student_id == uuid.UUID(student)))
        )


async def test_scn_sci_01_answer_from_served_content_then_prediction_then_back(
    new_client: NewClient,
) -> None:
    c, student = await science_student(new_client)
    sid = await start(c)
    r = await ask(c, sid, "Why does water evaporate?")
    assert r["matched"] is True and r["method"] == "fts"
    assert r["block_id"].startswith(S1 + ".")
    msgs = r["view"]["messages"]
    assert msgs[0]["text"] == "Good question! Here is what our lesson says:"
    block = next(m for m in msgs if m["kind"] == "block")
    assert block["block_id"] == r["block_id"] and block["is_draft"] is True
    q = next(m for m in msgs if m["kind"] == "question")
    assert q["question_id"] == f"{S1}.transfer-1" and q["needs_grader"] is True
    assert r["view"]["awaiting"] == "answer"

    t = await c.post(
        f"/api/lessons/{sid}/turn",
        json={
            "text": "Yes, the water goes into the air as vapour",
            "attempt_key": uuid.uuid4().hex,
        },
        headers=csrf(c),
    )
    v = t.json()["view"]
    assert t.json()["verdict"] == "ungraded"  # no grader without a key: saved, not checked
    assert v["question_id"] == f"{S1}.diag-1"  # back to where the child was
    assert await gaps(student) == []
    async with SessionLocal() as db:
        a = await db.scalar(select(Attempt).where(Attempt.session_id == uuid.UUID(sid)))
        assert a is not None and a.purpose == "prediction" and a.grader == "none"


async def test_out_of_scope_doubt_gets_the_authored_reply_and_is_logged(
    new_client: NewClient,
) -> None:
    c, student = await science_student(new_client)
    sid = await start(c)
    before = (await c.get(f"/api/lessons/{sid}")).json()
    r = await ask(c, sid, "Why is the sky blue?")
    assert r["matched"] is False
    assert r["view"]["messages"][0]["text"].startswith("I don't have a reviewed lesson on that yet")
    assert r["view"]["question_id"] == before["question_id"]  # nothing improvised, state unchanged
    [gap] = await gaps(student)
    assert (gap.question_text, gap.subject, gap.locale) == (
        "Why is the sky blue?",
        "science",
        "en-IN",
    )


async def test_only_served_content_is_searched(
    new_client: NewClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    c, student = await science_student(new_client)
    sid = await start(c)
    monkeypatch.setattr(settings, "content_serve_mode", "approved_only")  # nothing is approved
    r = await ask(c, sid, "Why does water evaporate?")
    assert r["matched"] is False and len(await gaps(student)) == 1


async def test_hindi_doubt_matches_hindi_content(new_client: NewClient) -> None:
    c, _ = await science_student(new_client, "hi-IN")
    sid = await start(c, "hi-IN")
    r = await ask(c, sid, "पानी भाप क्यों बनता है?")
    assert r["matched"] is True and r["block_id"].startswith(S1 + ".")


async def test_doubt_is_family_scoped(new_client: NewClient) -> None:
    c, _ = await science_student(new_client)
    sid = await start(c)
    other, _ = await science_student(new_client)
    r = await other.post(f"/api/lessons/{sid}/doubt", json={"text": "why"}, headers=csrf(other))
    assert r.status_code == 404


async def test_voice_tool_uses_the_childs_words(new_client: NewClient) -> None:
    _, child = await science_student(new_client)
    async with SessionLocal() as db:
        student = await db.get(Student, uuid.UUID(child))
        assert student is not None
        v = await service.start(db, redis_client, student, f"{S1}.lesson", "en-IN", "voice", False)
        sess = await db.get(LessonSession, v.session_id)
        assert sess is not None
        sess.call_id = f"rtc_{uuid.uuid4().hex[:8]}"
        await db.commit()
    async with SessionLocal() as db:
        out = await tools.dispatch(
            db,
            redis_client,
            settings,
            v.session_id,
            "student_lesson",
            "find_reviewed_answer",
            json.dumps({"question": "evaporation"}),
            tools.Transcript("item_1", "Why is the sky blue?"),
        )
    assert out["matched"] is False  # graded the transcript (the child's words), not the model's
    assert "I don't have a reviewed lesson on that yet" in out["say"][0]
