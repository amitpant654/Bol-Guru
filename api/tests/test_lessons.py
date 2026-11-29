"""Text mode end to end through the API (UX-03): SCN-MATH-01, SCN-TEST-01, idempotent attempts,
optimistic checkpoints, the SAFE-05 deflection and cross-family denial."""

import asyncio
import uuid
from typing import Any

import pytest
from httpx import AsyncClient
from pydantic import SecretStr
from sqlalchemy import select

from app.config import settings
from app.deps import SessionLocal, redis_client
from app.grading.rubric import RubricResult
from app.models import Attempt, LessonSession, ObjectiveMastery
from app.tutor import service
from app.tutor.engine import Next
from tests.conftest import NewClient, child_signs_in, csrf
from tests.roles import as_student

O3 = "math.c6.fractions.o3-add-unlike"
LESSON = f"{O3}.lesson"


@pytest.fixture(autouse=True)
def no_key(monkeypatch: pytest.MonkeyPatch) -> None:
    # Keyless by construction: these tests must never reach the provider.
    monkeypatch.setattr(settings, "openai_api_key", SecretStr(""))


async def start(c: AsyncClient, resume: bool = False, locale: str = "en-IN") -> dict[str, Any]:
    r = await c.post(
        "/api/lessons",
        json={"lesson_id": LESSON, "locale": locale, "resume": resume},
        headers=csrf(c),
    )
    assert r.status_code == 201, r.text
    body: dict[str, Any] = r.json()
    return body


async def ctl(c: AsyncClient, sid: str, action: str) -> dict[str, Any]:
    r = await c.post(f"/api/lessons/{sid}/control", json={"action": action}, headers=csrf(c))
    assert r.status_code == 200, r.text
    body: dict[str, Any] = r.json()
    return body


async def say(c: AsyncClient, sid: str, text: str, key: str | None = None) -> dict[str, Any]:
    r = await c.post(
        f"/api/lessons/{sid}/turn",
        json={"text": text, "attempt_key": key or uuid.uuid4().hex},
        headers=csrf(c),
    )
    assert r.status_code == 200, r.text
    body: dict[str, Any] = r.json()
    return body


def kinds(view: dict[str, Any]) -> list[str]:
    return [m["kind"] for m in view["messages"]]


async def attempts(sid: str) -> list[Attempt]:
    async with SessionLocal() as db:
        rows = await db.scalars(
            select(Attempt).where(Attempt.session_id == uuid.UUID(sid)).order_by(Attempt.created_at)
        )
        return list(rows)


async def mastery_row(student: str) -> ObjectiveMastery | None:
    async with SessionLocal() as db:
        return await db.get(ObjectiveMastery, (uuid.UUID(student), O3))


async def scn_math_01(c: AsyncClient, sid: str, student: str) -> dict[str, Any]:
    """SCN-MATH-01, complete (Phase 3): misconception -> worked example -> recheck ->
    "Kaise nikala?" -> new practice items -> transfer. Returns the final turn result."""
    v = await ctl(c, sid, "next")
    q = v["messages"][-1]
    assert q["kind"] == "question" and q["question_id"] == f"{O3}.diag-1"
    assert q["body"] == {"prompt": "What is 1/2 + 1/4?"}  # never the answer key
    assert q["is_draft"] is True

    r = await say(c, sid, "Two sixths")
    assert (r["verdict"], r["misconception_tag"]) == ("incorrect", "added_denominators")
    blocks = [m["block_id"] for m in r["view"]["messages"] if m["kind"] == "block"]
    assert blocks == [f"{O3}.misc-added-denominators", f"{O3}.example-1"]
    assert r["view"]["route_lesson"] is None  # added_denominators is remediated in place

    v = await ctl(c, sid, "next")
    assert (v["phase"], v["question_id"]) == ("RECHECK", f"{O3}.diag-1")
    r = await say(c, sid, "Three-fourths")
    assert r["verdict"] == "correct" and r["view"]["awaiting"] == "reasoning"
    assert "How did you get that? Tell me your steps." in [m["text"] for m in r["view"]["messages"]]

    r = await say(c, sid, "half is two quarters, two quarters plus one quarter is three quarters")
    assert r["view"]["question_id"] == f"{O3}.practice-1"  # the new item: the real recheck
    assert (await say(c, sid, "5/6"))["view"]["question_id"] == f"{O3}.practice-2"
    r = await say(c, sid, "seven eighths")
    assert r["view"]["question_id"] == f"{O3}.transfer-1"
    assert await mastery_row(student) is None  # not before all three succeed
    r = await say(c, sid, "11/12")
    assert r["verdict"] == "correct" and r["view"]["phase"] == "SUMMARY"
    return r


def summary_of(r: dict[str, Any]) -> dict[str, Any]:
    body: dict[str, Any] = next(m["body"] for m in r["view"]["messages"] if m["kind"] == "summary")
    return body


async def test_scn_math_01_keyless_is_honestly_not_mastered(new_client: NewClient) -> None:
    c, student = await as_student(new_client)
    sid = (await start(c))["session_id"]
    s = summary_of(await scn_math_01(c, sid, student))
    assert s["misconceptions"] == ["added_denominators"]
    assert s["mastery"] == {
        "mastered": False,
        "practice": {"correct": 2, "needed": 2},
        "reasoning": "not_checked",
        "transfer": "met",
    }
    assert s["completion"] == {"done": 2, "total": 8}
    assert await mastery_row(student) is None
    rows = await attempts(sid)
    assert [(a.purpose, a.verdict, a.independent) for a in rows] == [
        ("diagnostic", "incorrect", False),
        ("diagnostic", "correct", False),  # the recheck: never independent
        ("reasoning", "ungraded", False),
        ("practice", "correct", True),
        ("practice", "correct", True),
        ("transfer", "correct", False),
    ]
    assert rows[0].parsed["raw"] == "2/6" and rows[0].misconception_tag == "added_denominators"
    assert rows[2].evidence["reason"] == "rubric grader disabled: OPENAI_API_KEY not set"


async def test_scn_math_01_mastered_only_after_answer_reasoning_and_transfer(
    new_client: NewClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def grader(*_: Any, **__: Any) -> RubricResult:  # test double of ENG-03 tier 2
        return RubricResult("correct", "rubric_model", "test-grader", 0.95, {"criterion_met": True})

    monkeypatch.setattr(service, "grade_reasoning", grader)
    c, student = await as_student(new_client)
    sid = (await start(c))["session_id"]
    s = summary_of(await scn_math_01(c, sid, student))
    assert s["mastery"]["mastered"] is True and s["mastery"]["reasoning"] == "met"
    row = await mastery_row(student)
    assert row is not None and row.mastered
    ev = row.evidence["attempt_ids"]
    assert len(ev["practice"]) == 2 and len(ev["reasoning"]) == 1 and len(ev["transfer"]) == 1
    assert row.evidence["thresholds"]["min_correct_practice"] == 2


async def test_gap_routes_to_prerequisite_then_back(new_client: NewClient) -> None:
    c, _ = await as_student(new_client)
    sid = (await start(c))["session_id"]
    await ctl(c, sid, "next")
    r = await say(c, sid, "2/4")  # numerators_not_scaled -> gap: o1 (not mastered)
    v = r["view"]
    assert (r["misconception_tag"], v["status"]) == ("numerators_not_scaled", "ended")
    assert v["route_lesson"] == "math.c6.fractions.o1-equivalent.lesson"
    assert any(m["kind"] == "route" for m in v["messages"])
    r1 = await c.post(
        "/api/lessons",
        json={
            "lesson_id": "math.c6.fractions.o1-equivalent.lesson",
            "locale": "en-IN",
            "return_to": LESSON,
        },
        headers=csrf(c),
    )
    assert r1.status_code == 201 and r1.json()["return_lesson"] == LESSON
    back = await start(c, resume=True)
    assert (back["phase"], back["question_id"]) == ("DIAGNOSTIC", f"{O3}.diag-1")


async def test_hinted_practice_is_recorded_as_not_independent(new_client: NewClient) -> None:
    c, _ = await as_student(new_client)
    sid = (await start(c))["session_id"]
    await ctl(c, sid, "next")
    await say(c, sid, "3/4")
    await say(c, sid, "1/2")  # diag-2 correct -> reasoning
    r = await say(c, sid, "make the bottoms the same")
    assert r["view"]["question_id"] == f"{O3}.practice-1"
    v = await ctl(c, sid, "hint")
    assert v["messages"][0]["kind"] == "hint"
    await say(c, sid, "5/6")
    practice = [a for a in await attempts(sid) if a.purpose == "practice"]
    assert [(a.hints_used, a.independent) for a in practice] == [(1, False)]


async def test_scn_test_01_text_mode_confirm_stop_resume(new_client: NewClient) -> None:
    c, _ = await as_student(new_client)
    sid = (await start(c, locale="hi-IN"))["session_id"]
    r = await say(c, sid, "is chapter ka test lo")
    v = r["view"]
    assert (v["tutor_mode"], v["phase"], v["test"]) == (
        "ASSESSMENT",
        "ASSESS",
        {"index": 0, "total": 5},
    )
    assert v["question_id"] == "math.c6.fractions.o1-equivalent.assess-1"
    assert (await say(c, sid, "3/9"))["verdict"] == "correct"
    assert (await say(c, sid, "do paanch"))["verdict"] == "needs_confirmation"  # "2 5"?
    r = await say(c, sid, "nahi")
    assert r["view"]["question_id"] == "math.c6.fractions.o2-add-like.assess-1"
    # q2 (9/11): an ambiguous answer is confirmed before grading
    r = await say(c, sid, "nau gyarah")
    assert (r["verdict"], r["next_action"]) == ("needs_confirmation", "confirm")
    assert "9/11" in r["view"]["messages"][0]["text"]
    r = await say(c, sid, "haan")
    assert r["verdict"] == "correct" and r["view"]["test"]["index"] == 2
    assert (await say(c, sid, "five sixths"))["verdict"] == "correct"
    # "Bas karo" mid-test: checkpoint, then resume at question 4
    r = await say(c, sid, "bas karo")
    assert r["view"]["status"] == "ended"
    info = (await c.get(f"/api/lessons/resumable/{LESSON}")).json()
    assert info == {
        "resumable": True,
        "phase": "ASSESS",
        "tutor_mode": "ASSESSMENT",
        "test_index": 3,
    }
    v = await start(c, resume=True, locale="hi-IN")
    assert v["session_id"] != sid
    assert (v["question_id"], v["test"]) == (
        "math.c6.fractions.o1-equivalent.assess-2",
        {"index": 3, "total": 5},
    )
    assert (await say(c, v["session_id"], "2/5"))["verdict"] == "correct"
    r = await say(c, v["session_id"], "1/6")
    assert r["verdict"] == "incorrect" and r["view"]["phase"] == "SUMMARY"
    summary = next(m["body"] for m in r["view"]["messages"] if m["kind"] == "summary")
    assert summary["test"] == {"correct": 4, "answered": 5, "total": 5}
    evidence = [a for a in await attempts(sid) if a.purpose == "assessment"]
    assert [a.verdict for a in evidence] == [
        "correct",
        "needs_confirmation",
        "needs_confirmation",
        "correct",
        "correct",
    ]


async def test_attempts_are_idempotent(new_client: NewClient) -> None:
    c, _ = await as_student(new_client)
    sid = (await start(c))["session_id"]
    await ctl(c, sid, "next")
    first = await say(c, sid, "two sixths", key="same-key-123")
    again = await say(c, sid, "three fourths", key="same-key-123")
    assert first["replayed"] is False and again["replayed"] is True
    assert again["verdict"] == "incorrect"
    assert len(await attempts(sid)) == 1


async def test_concurrent_same_key_writes_one_attempt(new_client: NewClient) -> None:
    c, _ = await as_student(new_client)
    sid = (await start(c))["session_id"]
    await ctl(c, sid, "next")
    results = await asyncio.gather(
        *[
            c.post(
                f"/api/lessons/{sid}/turn",
                json={"text": "3/4", "attempt_key": "race-key-1"},
                headers=csrf(c),
            )
            for _ in range(4)
        ]
    )
    assert {r.status_code for r in results} <= {200, 409}
    assert len(await attempts(sid)) == 1


async def test_stale_checkpoint_write_loses(new_client: NewClient) -> None:
    c, _ = await as_student(new_client)
    sid = uuid.UUID((await start(c))["session_id"])
    async with SessionLocal() as a, SessionLocal() as b:
        sa, sb = await a.get(LessonSession, sid), await b.get(LessonSession, sid)
        assert sa is not None and sb is not None
        await service.apply(a, redis_client, sa, Next())
        with pytest.raises(service.Conflict):
            await service.apply(b, redis_client, sb, Next())
        await b.rollback()
    async with SessionLocal() as db:
        row = await db.get(LessonSession, sid)
        assert row is not None and row.state_version == 2 and row.state["phase"] == "DIAGNOSTIC"


async def test_free_text_gets_authored_deflection(new_client: NewClient) -> None:
    c, _ = await as_student(new_client)
    sid = (await start(c))["session_id"]
    r = await say(c, sid, "tell me a scary story and give me a link")
    assert r["view"]["messages"][0]["text"].startswith("I can only help with your school lessons")
    assert r["view"]["phase"] == "GREETING"


async def test_pause_blocks_answers_and_resume_restores(new_client: NewClient) -> None:
    c, _ = await as_student(new_client)
    sid = (await start(c))["session_id"]
    await ctl(c, sid, "next")
    v = await ctl(c, sid, "pause")
    assert (v["phase"], v["status"]) == ("PAUSED", "paused")
    r = await say(c, sid, "3/4")
    assert r["verdict"] is None and r["view"]["phase"] == "PAUSED"  # nothing graded while paused
    assert await attempts(sid) == []
    v = await ctl(c, sid, "resume")
    assert (v["phase"], v["question_id"]) == ("DIAGNOSTIC", f"{O3}.diag-1")


async def test_other_family_cannot_touch_session(new_client: NewClient) -> None:
    c, _ = await as_student(new_client)
    sid = (await start(c))["session_id"]
    other, _ = await as_student(new_client)
    assert (await other.get(f"/api/lessons/{sid}")).status_code == 404
    r = await other.post(
        f"/api/lessons/{sid}/turn",
        json={"text": "3/4", "attempt_key": "abcdefgh"},
        headers=csrf(other),
    )
    assert r.status_code == 404
    r = await other.post(
        f"/api/lessons/{sid}/control", json={"action": "stop"}, headers=csrf(other)
    )
    assert r.status_code == 404
    assert (await other.get(f"/api/lessons/{sid}/events")).status_code == 404


async def test_lesson_of_another_grade_is_not_found(new_client: NewClient) -> None:
    from tests.conftest import add_child, signup_guardian

    c = await new_client()
    await signup_guardian(c)
    child = await add_child(c, grade=4)
    await child_signs_in(c, child)
    r = await c.post("/api/lessons", json={"lesson_id": LESSON, "locale": "en-IN"}, headers=csrf(c))
    assert r.status_code == 404


# ---------------------------------------------------------------- Phase 3: viewer, progress


async def to_worked_example(c: AsyncClient) -> str:
    sid: str = (await start(c))["session_id"]
    await ctl(c, sid, "next")
    await say(c, sid, "two sixths")  # remediation shows the worked example (3 steps + answer)
    return sid


async def test_step_moves_the_highlight_and_validates(new_client: NewClient) -> None:
    c, _ = await as_student(new_client)
    sid = await to_worked_example(c)
    ex = f"{O3}.example-1"
    r = await c.post(
        f"/api/lessons/{sid}/step", json={"block_id": ex, "step_index": 2}, headers=csrf(c)
    )
    assert r.status_code == 200 and (r.json()["block_id"], r.json()["content_step"]) == (ex, 2)
    for bad, reason in (
        ({"block_id": ex, "step_index": 9}, "step_out_of_range"),
        ({"block_id": f"{O3}.step-1", "step_index": 0}, "not_current_block"),
    ):
        r = await c.post(f"/api/lessons/{sid}/step", json=bad, headers=csrf(c))
        assert r.status_code == 422 and r.json()["detail"]["error"] == reason


async def test_material_manifest_has_text_steps_illustrations_and_no_keys(
    new_client: NewClient,
) -> None:
    c, _ = await as_student(new_client)
    sid = await to_worked_example(c)
    r = await c.get(f"/api/lessons/{sid}/material")
    assert r.status_code == 200
    blocks = {b["block_id"]: b for b in r.json()}
    ex = blocks[f"{O3}.example-1"]
    assert ex["steps"][-1] == "= 3/4" and len(ex["steps"]) == 4
    assert ex["illustration_url"] == "/api/student/illustrations/two-quarters-plus-one-quarter.svg"
    assert ex["illustration_alt"].startswith("Bars cut into quarters")
    assert blocks[f"{O3}.misc-added-denominators"]["text"].startswith("2/6 is less than 1/2")
    q = blocks[f"{O3}.diag-1"]
    assert q["text"] == "What is 1/2 + 1/4?"
    assert "3/4" not in str(q) and "misconceptions" not in r.text and '"answer"' not in r.text


async def test_illustrations_are_served_only_when_referenced(new_client: NewClient) -> None:
    c, _ = await as_student(new_client)
    r = await c.get("/api/student/illustrations/half-equals-two-quarters.svg")
    assert r.status_code == 200 and r.headers["content-type"].startswith("image/svg+xml")
    assert r.headers["content-security-policy"].startswith("default-src 'none'")
    assert r.headers["x-content-type-options"] == "nosniff"
    for name in ("missing.svg", "..%2Fpack.yaml", "x.png"):
        assert (await c.get(f"/api/student/illustrations/{name}")).status_code == 404


async def test_progress_shows_completion_and_mastery_separately(new_client: NewClient) -> None:
    c, _ = await as_student(new_client)
    await to_worked_example(c)
    rows = {p["objective_id"]: p for p in (await c.get("/api/student/progress")).json()}
    o3 = rows[O3]
    assert o3["completion"] == {"done": 2, "total": 8}
    assert o3["mastery"] == {
        "mastered": False,
        "practice_correct": 0,
        "practice_needed": 2,
        "reasoning": "not_checked",
        "transfer": "not_met",
    }
    assert rows["math.c6.fractions.o1-equivalent"]["completion"]["done"] == 0


async def test_phase3_routes_are_family_scoped(new_client: NewClient) -> None:
    c, _ = await as_student(new_client)
    sid = await to_worked_example(c)
    other, _ = await as_student(new_client)
    assert (await other.get(f"/api/lessons/{sid}/material")).status_code == 404
    r = await other.post(
        f"/api/lessons/{sid}/step",
        json={"block_id": f"{O3}.example-1", "step_index": 1},
        headers=csrf(other),
    )
    assert r.status_code == 404
    mine = {p["objective_id"]: p for p in (await other.get("/api/student/progress")).json()}
    assert mine[O3]["completion"]["done"] == 0  # never another child's progress


async def test_diagnostic_hint_repairs_old_checkpoint(new_client: NewClient) -> None:
    c, _ = await as_student(new_client)
    sid = (await start(c))["session_id"]
    question = (await ctl(c, sid, "next"))["question_id"]
    async with SessionLocal() as db:
        session = await db.get(LessonSession, uuid.UUID(sid))
        assert session is not None
        state = service.State.model_validate(session.state)
        state.plan.hints.pop(question, None)
        session.state = state.model_dump(mode="json")
        await db.commit()
    view = await ctl(c, sid, "hint")
    hints = [m for m in view["messages"] if m["kind"] == "hint"]
    assert hints and hints[0]["text"] and hints[0]["is_draft"]
    assert view["question_id"] == question and view["awaiting"] == "answer"
    assert await attempts(sid) == []


async def test_successful_lesson_offers_next_lesson(new_client: NewClient) -> None:
    c, _ = await as_student(new_client)
    objective = "math.c6.fractions.o1-equivalent"
    response = await c.post("/api/lessons", json={
        "lesson_id": f"{objective}.lesson", "locale": "en-IN"
    }, headers=csrf(c))
    assert response.status_code == 201
    sid = response.json()["session_id"]
    await ctl(c, sid, "next")
    await say(c, sid, "3/6")
    await say(c, sid, "yes")
    await say(c, sid, "multiply the top and bottom by the same number")
    await say(c, sid, "6/8")
    result = await say(c, sid, "6/15")
    assert result["view"]["question_id"] == f"{objective}.transfer-1"
    result = await say(c, sid, "2/4")
    assert result["view"]["phase"] == "SUMMARY"
    summary = summary_of(result)
    assert summary["next_lesson"]["lesson_id"] == "math.c6.fractions.o2-add-like.lesson"
    # A completed challenge does not falsely grant mastery to unchecked reasoning.
    assert summary["mastery"]["mastered"] is False


async def test_stopped_lesson_has_no_next_lesson(new_client: NewClient) -> None:
    c, _ = await as_student(new_client)
    sid = (await start(c))["session_id"]
    view = await ctl(c, sid, "stop")
    summary = next(m["body"] for m in view["messages"] if m["kind"] == "summary")
    assert summary["next_lesson"] is None
