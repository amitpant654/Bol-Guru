"""Pilot recommendations, language persistence and checkpoint continuity."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.deps import SessionLocal
from app.models import LessonSession, Student
from app.tutor import journey, service
from app.tutor.engine import Plan, State, resume_from
from tests.conftest import NewClient, csrf
from tests.roles import as_student


def test_active_checkpoint_keeps_answer_prompt() -> None:
    state = State(locale="en-IN", plan=Plan(), phase="QUESTION", awaiting="answer")
    restored = resume_from(state)
    assert restored.phase == "QUESTION"
    assert restored.awaiting == "answer"


async def test_language_is_saved_for_only_the_signed_in_student(new_client: NewClient) -> None:
    client, sid = await as_student(new_client)
    other, other_sid = await as_student(new_client)
    response = await client.patch("/api/student/preferences",
                                  json={"preferred_locale": "hi-IN"}, headers=csrf(client))
    assert response.status_code == 200
    assert (await client.get("/api/student/me")).json()["preferred_locale"] == "hi-IN"
    assert (await other.get("/api/student/me")).json()["preferred_locale"] == "en-IN"
    assert sid != other_sid
    invalid = await client.patch("/api/student/preferences",
                                 json={"preferred_locale": "mr-IN"}, headers=csrf(client))
    assert invalid.status_code == 422


async def test_completed_unmastered_skill_gets_followup(new_client: NewClient) -> None:
    _, sid = await as_student(new_client)
    async with SessionLocal() as db:
        student = await db.get(Student, uuid.UUID(sid))
        assert student is not None
        initial = await journey.build(db, student)
        assert initial.next_activity is not None
        activity = initial.next_activity
        old = datetime.now(UTC) - timedelta(days=2)
        db.add(LessonSession(
            student_id=student.id, family_id=student.family_id,
            lesson_id=activity.lesson_id, mode="text", locale="en-IN", status="ended",
            state=State(locale="en-IN", plan=Plan(), phase="SUMMARY").model_dump(mode="json"),
            started_at=old, ended_at=old,
        ))
        await db.commit()
        result = await journey.build(db, student)
        assert result.next_activity is not None
        assert result.next_activity.kind == "practice"
        assert result.next_activity.lesson_id == activity.lesson_id
        assert result.skills[0].state == "practising"


async def test_test_questions_cover_each_chapter_objective(new_client: NewClient) -> None:
    _, sid = await as_student(new_client)
    async with SessionLocal() as db:
        student = await db.get(Student, uuid.UUID(sid))
        assert student is not None
        home = await journey.build(db, student)
        first = home.skills[0]
        plan = await service.build_plan(db, first.objective_id, "en-IN", student.id)
        from app.models import ContentItem

        covered = set(await db.scalars(select(ContentItem.objective_id).where(
            ContentItem.id.in_(plan.test))))
        assert covered == {skill.objective_id for skill in home.skills}
        assert len(plan.test) == len(set(plan.test))
