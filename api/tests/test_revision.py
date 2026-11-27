"""ENG-07: spaced-revision scheduling (pure rule), the worker job, and a revision session."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from app.deps import SessionLocal, engine
from app.models import RevisionItem
from app.tutor import revision
from tests.conftest import NewClient, csrf
from tests.roles import as_student

NOW = datetime(2026, 11, 28, 6, 0, tzinfo=UTC)
O1 = "math.c6.fractions.o1-equivalent"
INTERVALS = [1, 3, 7, 21]


@pytest.mark.parametrize(
    ("step", "ok", "want_step", "want_days"),
    [
        (0, True, 1, 3),
        (1, True, 2, 7),
        (2, True, 3, 21),
        (3, True, 4, None),
        (2, False, 0, 1),
        (0, False, 0, 1),
    ],
)
def test_next_due(step: int, ok: bool, want_step: int, want_days: int | None) -> None:
    new_step, due = revision.next_due(INTERVALS, step, ok, NOW)
    assert new_step == want_step
    assert due == (None if want_days is None else NOW + timedelta(days=want_days))


def test_pick_items_rotates() -> None:
    items = ["p1", "p2", "p3"]
    assert revision.pick_items(items, 0, 2) == ["p1", "p2"]
    assert revision.pick_items(items, 1, 2) == ["p3", "p1"]
    assert revision.pick_items([], 0, 2) == []


async def master(student: str, objective: str, at: datetime) -> None:
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO objective_mastery (student_id, objective_id, mastered, evidence) "
                "VALUES (:s, :o, true, CAST(:e AS jsonb))"
            ),
            {"s": student, "o": objective, "e": f'{{"mastered_at": "{at.isoformat()}"}}'},
        )


async def test_job_schedules_review_zero_once(new_client: NewClient) -> None:
    _, student = await as_student(new_client)
    await master(student, O1, NOW)
    async with SessionLocal() as db:
        assert await revision.schedule_new(db) >= 1
        assert await revision.schedule_new(db) == 0  # idempotent
        item = await db.get(RevisionItem, (uuid.UUID(student), O1))
        assert item is not None and (item.step, item.due_at) == (0, NOW + timedelta(days=1))


async def test_due_revision_surfaces_and_a_review_moves_the_schedule(
    new_client: NewClient,
) -> None:
    c, student = await as_student(new_client)
    past = datetime.now(UTC) - timedelta(days=2)
    await master(student, O1, past)
    async with SessionLocal() as db:
        await revision.schedule_new(db)
    me = (await c.get("/api/student/me")).json()
    assert [d["objective_id"] for d in me["revision_due"]] == [O1]

    r = await c.post(
        "/api/lessons",
        json={"lesson_id": f"{O1}.lesson", "locale": "en-IN", "kind": "revision"},
        headers=csrf(c),
    )
    assert r.status_code == 201, r.text
    v = r.json()
    assert v["kind"] == "revision"
    sid = v["session_id"]
    v = (
        await c.post(f"/api/lessons/{sid}/control", json={"action": "next"}, headers=csrf(c))
    ).json()
    answers = {
        "math.c6.fractions.o1-equivalent.practice-1": "6/8",
        "math.c6.fractions.o1-equivalent.practice-2": "6/15",
    }
    for _ in range(2):
        qid = v["question_id"]
        r = await c.post(
            f"/api/lessons/{sid}/turn",
            json={"text": answers.get(qid, "1/2"), "attempt_key": uuid.uuid4().hex},
            headers=csrf(c),
        )
        v = r.json()["view"]
    assert v["phase"] == "SUMMARY"
    async with SessionLocal() as db:
        item = await db.get(RevisionItem, (uuid.UUID(student), O1))
        assert item is not None and item.last_reviewed_at is not None
        assert item.due_at is not None and item.due_at > datetime.now(UTC)
    assert (await c.get("/api/student/me")).json()["revision_due"] == []


async def test_revision_needs_a_due_schedule(new_client: NewClient) -> None:
    c, _ = await as_student(new_client)
    r = await c.post(
        "/api/lessons",
        json={"lesson_id": f"{O1}.lesson", "locale": "en-IN", "kind": "revision"},
        headers=csrf(c),
    )
    assert r.status_code == 404
