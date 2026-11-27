"""Phase 4 English (ADR-0008): form grading (ENG-03 tier 1), the rubric tier, LANG-05 accent
neutrality on the grading side, and SCN-ENG-01 end to end in text mode."""

import uuid
from typing import Any

import pytest
from httpx import AsyncClient
from pydantic import SecretStr
from sqlalchemy import select

from app.config import settings
from app.deps import SessionLocal
from app.grading.grade import grade_text
from app.grading.numbers import Lexicon
from app.grading.rubric import RubricResult
from app.models import Attempt
from app.tutor import service
from tests.conftest import NewClient, csrf

E3 = "english.c6.past.e3-time-words"
WENT = {
    "answer": {"type": "form", "value": "went"},
    "misconceptions": [
        {"answer": "did went", "tag": "double_past"},
        {"answer": "goed", "tag": "overregularized_ed"},
        {"answer": "go", "tag": "present_for_past"},
    ],
}
LEX = Lexicon()


@pytest.mark.parametrize(
    ("said", "outcome", "tag"),
    [
        ("Yesterday I went to school.", "correct", None),
        ("went", "correct", None),
        ("yesterday i WENT to school", "correct", None),
        ("Yesterday I go to school.", "incorrect", "present_for_past"),
        ("Yesterday I goed to school", "incorrect", "overregularized_ed"),
        ("Yesterday I did went to school", "incorrect", "double_past"),
        ("I walked to school", "undecided", None),
        ("", "undecided", None),
    ],
)
def test_form_grading(said: str, outcome: str, tag: str | None) -> None:
    g = grade_text(said, WENT, {}, LEX)
    assert (g.outcome, g.misconception_tag) == (outcome, tag)


@pytest.mark.parametrize(
    "said",
    [
        "Yesterday I go to school.",
        "yesterday i go to school",
        "Umm, yesterday I go to school!",
        "YESTERDAY I GO TO SCHOOL",
        "Yesterday, I go to school ...",
    ],
)
def test_lang05_grade_depends_on_words_not_delivery(said: str) -> None:
    """LANG-05: grading sees only text (typed or the provider transcript); fillers, case and
    punctuation, which vary with how a sentence is spoken, never change the grade."""
    g = grade_text(said, WENT, {}, LEX)
    assert (g.outcome, g.misconception_tag) == ("incorrect", "present_for_past")


@pytest.fixture(autouse=True)
def no_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "openai_api_key", SecretStr(""))


async def start(c: AsyncClient, lesson: str) -> str:
    r = await c.post(
        "/api/lessons", json={"lesson_id": f"{lesson}.lesson", "locale": "en-IN"}, headers=csrf(c)
    )
    assert r.status_code == 201, r.text
    sid: str = r.json()["session_id"]
    return sid


async def say(c: AsyncClient, sid: str, text: str) -> dict[str, Any]:
    r = await c.post(
        f"/api/lessons/{sid}/turn",
        json={"text": text, "attempt_key": uuid.uuid4().hex},
        headers=csrf(c),
    )
    assert r.status_code == 200, r.text
    body: dict[str, Any] = r.json()
    return body


async def ctl(c: AsyncClient, sid: str, action: str) -> dict[str, Any]:
    r = await c.post(f"/api/lessons/{sid}/control", json={"action": action}, headers=csrf(c))
    body: dict[str, Any] = r.json()
    return body


async def english_student(new_client: NewClient) -> AsyncClient:
    from tests.conftest import add_child, signup_guardian

    c = await new_client()
    await signup_guardian(c)
    child = await add_child(c, subjects=["mathematics", "english", "science"])
    assert (await c.post(f"/api/students/{child}/session", headers=csrf(c))).status_code == 201
    return c


async def test_scn_eng_01_text_mode(new_client: NewClient) -> None:
    c = await english_student(new_client)
    sid = await start(c, E3)
    v = await ctl(c, sid, "next")
    assert v["messages"][-1]["body"]["prompt"] == "Say this for yesterday: 'I go to school.'"
    r = await say(c, sid, "Yesterday I go to school.")
    assert (r["verdict"], r["misconception_tag"]) == ("incorrect", "present_for_past")
    assert r["view"]["messages"][0]["text"] == "For yesterday, say 'went'. Try again."
    await ctl(c, sid, "next")  # after the authored remediation: try again (recheck)
    r = await say(c, sid, "Yesterday I went to school.")
    assert r["verdict"] == "correct" and r["view"]["awaiting"] == "reasoning"


async def test_rubric_only_item_is_flagged_and_unchecked_without_key(new_client: NewClient) -> None:
    c = await english_student(new_client)
    sid = await start(c, E3)
    await ctl(c, sid, "next")
    await say(c, sid, "Yesterday I went to school.")
    await say(c, sid, "Last week we played kabaddi.")
    r = await say(c, sid, "because yesterday is past")  # reasoning (ungraded keyless)
    assert r["view"]["question_id"] == f"{E3}.practice-1"
    await say(c, sid, "Last night they watched a film.")
    r = await say(c, sid, "Two days ago Riya wrote a poem.")
    q = [m for m in r["view"]["messages"] if m["kind"] == "question"][-1]
    assert q["question_id"] == f"{E3}.transfer-1" and q["needs_grader"] is True
    assert r["view"]["grader_available"] is False
    r = await say(c, sid, "Yesterday I helped my mother.")
    assert r["verdict"] == "ungraded" and r["view"]["phase"] == "SUMMARY"  # neutral, not wrong
    assert any("answer checker unavailable" in (m["text"] or "") for m in r["view"]["messages"])


async def test_undecided_form_answer_is_asked_again_without_key(new_client: NewClient) -> None:
    c = await english_student(new_client)
    sid = await start(c, E3)
    await ctl(c, sid, "next")
    r = await say(c, sid, "I like school")
    assert r["next_action"] == "ask_again"
    assert r["view"]["messages"][0]["text"].startswith("I couldn't check that")


async def test_rubric_tier_uses_english_instructions(
    new_client: NewClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: dict[str, Any] = {}

    async def grader(_: Any, **kw: Any) -> RubricResult:
        seen.update(kw)
        return RubricResult("correct", "rubric_model", "test-grader", 0.9, {})

    monkeypatch.setattr(service, "grade_with_rubric", grader)
    monkeypatch.setattr(settings, "openai_api_key", SecretStr("sk-test-not-real"))
    c = await english_student(new_client)
    sid = await start(c, E3)
    await ctl(c, sid, "next")
    r = await say(c, sid, "I walked to school yesterday")  # tier 1 undecided -> tier 2
    assert r["verdict"] == "correct"
    assert seen["subject"] == "english" and "simple past" in seen["criterion"]
    async with SessionLocal() as db:
        a = await db.scalar(select(Attempt).where(Attempt.session_id == uuid.UUID(sid)))
        assert a is not None and (a.grader, a.grader_model, a.confidence) == (
            "rubric_model",
            "test-grader",
            0.9,
        )
        assert a.rubric_version == 1
