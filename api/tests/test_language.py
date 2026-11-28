"""Phase 5 language (ADR-0009): explicit switches keep the position (SCN-LANG-01), planned
languages are declined with an offer (SCN-LANG-02, LANG-03), language is never inferred
(LANG-04), and Hinglish choices work (LANG-01)."""

import asyncio
import uuid
from functools import cache
from pathlib import Path
from typing import Any

import pytest
from httpx import AsyncClient
from pydantic import SecretStr

from app.config import settings
from app.content.loader import load_tree
from app.deps import SessionLocal, redis_client
from app.grading.numbers import Lexicon, language_request, option_number
from app.models import LessonSession
from app.voice.sideband import CallRunner
from tests.conftest import NewClient, add_child, csrf, signup_guardian
from tests.fake_realtime import FakeRealtime, load
from tests.roles import as_student

O3 = "math.c6.fractions.o3-add-unlike"


@cache
def lex() -> Lexicon:
    return Lexicon.from_packs(load_tree(Path(settings.content_dir)).packs.values())


@pytest.mark.parametrize(
    ("said", "want"),
    [
        ("Hindi mein samjhao", "hi-IN"),
        ("hindi me batao please", "hi-IN"),
        ("हिंदी में", "hi-IN"),
        ("Can you explain in Hindi?", "hi-IN"),
        ("English mein", "en-IN"),
        ("in english please", "en-IN"),
        ("Marathi mein padhao", "mr-IN"),
        ("मराठी में", "mr-IN"),
        ("en español", "es"),
        ("I like Hindi movies", None),
        ("teen chauthai", None),
    ],
)
def test_language_request(said: str, want: str | None) -> None:
    assert language_request(said, lex()) == want


@pytest.mark.parametrize(
    ("said", "want"),
    [
        ("pehla wala", 1),
        ("the second one", 2),
        ("doosra", 2),
        ("तीसरा वाला", 3),
        ("option 1", 1),
        ("pehla ya doosra", None),
        ("haan", None),
    ],
)
def test_option_number(said: str, want: int | None) -> None:
    assert option_number(said, lex()) == want


@pytest.fixture(autouse=True)
def no_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "openai_api_key", SecretStr(""))


async def say(c: AsyncClient, sid: str, text: str) -> dict[str, Any]:
    r = await c.post(
        f"/api/lessons/{sid}/turn",
        json={"text": text, "attempt_key": uuid.uuid4().hex},
        headers=csrf(c),
    )
    assert r.status_code == 200, r.text
    body: dict[str, Any] = r.json()
    return body


async def at_diag(c: AsyncClient, lesson: str = f"{O3}.lesson") -> dict[str, Any]:
    r = await c.post("/api/lessons", json={"lesson_id": lesson, "locale": "en-IN"}, headers=csrf(c))
    sid = r.json()["session_id"]
    v: dict[str, Any] = (
        await c.post(f"/api/lessons/{sid}/control", json={"action": "next"}, headers=csrf(c))
    ).json()
    return v


async def test_scn_lang_01_switch_keeps_block_question_and_state(new_client: NewClient) -> None:
    c, _ = await as_student(new_client)
    v = await at_diag(c)
    r = await say(c, v["session_id"], "Hindi mein samjhao")
    w = r["view"]
    assert (w["locale"], w["question_id"], w["phase"]) == ("hi-IN", v["question_id"], v["phase"])
    assert w["state_version"] == v["state_version"] + 1
    q = next(m for m in w["messages"] if m["kind"] == "question")
    assert q["body"]["prompt"] == "आधा (1/2) + एक चौथाई (1/4) कितना होगा?"
    assert (await say(c, v["session_id"], "teen chauthai"))["verdict"] == "correct"
    back = await say(c, v["session_id"], "in English please")
    assert back["view"]["locale"] == "en-IN"


@pytest.mark.parametrize(
    ("ask", "line"),
    [
        (
            "Marathi mein padhao",
            "I can't teach in Marathi yet. Shall we continue in Hindi or English?",
        ),
        (
            "Can you explain in Spanish?",
            "I can't teach in Spanish yet. Shall we continue in Hindi or English?",
        ),
    ],
)
async def test_scn_lang_02_planned_languages_are_declined_with_an_offer(
    new_client: NewClient, ask: str, line: str
) -> None:
    c, _ = await as_student(new_client)
    v = await at_diag(c)
    r = await say(c, v["session_id"], ask)
    assert r["view"]["messages"][0]["text"] == line
    assert (r["view"]["locale"], r["view"]["state_version"]) == ("en-IN", v["state_version"])


async def test_hinglish_choice_is_understood(new_client: NewClient) -> None:
    c = await new_client()
    await signup_guardian(c)
    child = await add_child(c, subjects=["mathematics", "english", "science"])
    await c.post(f"/api/students/{child}/session", headers=csrf(c))
    v = await at_diag(c, "science.c6.water.s2-faster-slower.lesson")
    assert v["question_id"].endswith("s2-faster-slower.diag-1")  # spread / folded / same
    assert (await say(c, v["session_id"], "pehla wala"))["verdict"] == "correct"


async def voice(new_client: NewClient) -> tuple[uuid.UUID, str]:
    from app.models import Student
    from app.tutor import service

    _, child = await as_student(new_client)
    call_id = f"rtc_{uuid.uuid4().hex[:10]}"
    async with SessionLocal() as db:
        student = await db.get(Student, uuid.UUID(child))
        assert student is not None
        v = await service.start(db, redis_client, student, f"{O3}.lesson", "en-IN", "voice", False)
        sess = await db.get(LessonSession, v.session_id)
        assert sess is not None
        sess.call_id = call_id
        await db.commit()
    return v.session_id, call_id


async def run(script: str, sid: uuid.UUID, call_id: str) -> FakeRealtime:
    async with FakeRealtime(load(script)) as fake:
        cfg = settings.model_copy(
            update={
                "openai_base_url": f"http://127.0.0.1:{fake.port}/v1",
                "openai_api_key": SecretStr("sk-test-not-real"),
                "openai_realtime_model": "gpt-realtime-2.1",
            }
        )
        await asyncio.wait_for(CallRunner(cfg, redis_client, SessionLocal, sid, call_id).run(), 30)
    return fake


async def test_voice_language_request_switches_and_retunes_the_tutor(new_client: NewClient) -> None:
    sid, call_id = await voice(new_client)
    fake = await run("lang_request", sid, call_id)
    update = fake.sent("session.update")[0]["session"]["instructions"]
    assert "Hindi (Hinglish is fine)" in update
    async with SessionLocal() as db:
        row = await db.get(LessonSession, sid)
        assert row is not None and row.state["locale"] == "hi-IN"


async def test_lang_04_detected_language_never_switches(new_client: NewClient) -> None:
    sid, call_id = await voice(new_client)
    fake = await run("lang04_no_inference", sid, call_id)
    assert fake.sent("session.update") == []
    async with SessionLocal() as db:
        row = await db.get(LessonSession, sid)
        assert row is not None and row.state["locale"] == "en-IN"


async def test_language_toggle_route(new_client: NewClient) -> None:
    c, _ = await as_student(new_client)
    v = await at_diag(c)
    sid = v["session_id"]
    r = (
        await c.post(f"/api/lessons/{sid}/locale", json={"locale": "hi-IN"}, headers=csrf(c))
    ).json()
    assert r["switched"] is True and r["view"]["question_id"] == v["question_id"]
    r = (
        await c.post(f"/api/lessons/{sid}/locale", json={"locale": "mr-IN"}, headers=csrf(c))
    ).json()
    assert r["switched"] is False and r["locale"] == "hi-IN"
    assert r["view"]["messages"][0]["text"].startswith("मैं अभी मराठी में नहीं पढ़ा सकता")
    other, _ = await as_student(new_client)
    resp = await other.post(
        f"/api/lessons/{sid}/locale", json={"locale": "en-IN"}, headers=csrf(other)
    )
    assert resp.status_code == 404
