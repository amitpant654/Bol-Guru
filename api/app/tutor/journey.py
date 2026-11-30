"""Student activities derived from curriculum, checkpoints and saved learning evidence."""

from datetime import UTC, datetime, timedelta
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.content.serve import allowed_statuses
from app.models import (
    Chapter,
    ContentItem,
    ContentVariant,
    Lesson,
    LessonSession,
    Objective,
    ObjectiveMastery,
    ObjectivePrerequisite,
    RevisionItem,
    Student,
    Textbook,
    Topic,
)


class Skill(BaseModel):
    objective_id: str
    lesson_id: str
    titles: dict[str, str]
    subject: str
    available: bool
    state: Literal["new", "practising", "mastered"]
    followup_due_at: datetime | None = None


class Activity(BaseModel):
    lesson_id: str
    titles: dict[str, str]
    subject: str
    kind: Literal["resume", "revision", "practice", "learn"]
    reason: str
    due_at: datetime | None = None


class Journey(BaseModel):
    skills: list[Skill]
    next_activity: Activity | None


async def build(db: AsyncSession, student: Student) -> Journey:
    rows = (await db.execute(
        select(Objective, Lesson.id, Textbook.subject_id).select_from(Objective)
        .join(Lesson, Lesson.objective_id == Objective.id)
        .join(Topic, Topic.id == Objective.topic_id)
        .join(Chapter, Chapter.id == Topic.chapter_id)
        .join(Textbook, Textbook.id == Chapter.textbook_id)
        .where(Textbook.grade_id == student.grade, Textbook.subject_id.in_(student.subjects))
        .order_by(Chapter.id, Topic.position, Objective.position)
    )).all()
    ids = [o.id for o, _, _ in rows]
    content = (await db.execute(
        select(ContentItem.objective_id, ContentItem.kind)
        .join(ContentVariant, ContentVariant.item_id == ContentItem.id)
        .where(ContentItem.objective_id.in_(ids), ContentVariant.locale == student.preferred_locale,
               ContentVariant.review_status.in_(allowed_statuses()))
    )).all()
    kinds: dict[str, set[str]] = {}
    for oid, kind in content:
        kinds.setdefault(oid, set()).add(kind)
    required = {"diagnostic_question", "explanation_step", "worked_example",
                "practice_question", "transfer_question", "rubric"}
    mastered = set(await db.scalars(select(ObjectiveMastery.objective_id).where(
        ObjectiveMastery.student_id == student.id, ObjectiveMastery.mastered,
        ObjectiveMastery.objective_id.in_(ids))))
    sessions = (await db.scalars(select(LessonSession).where(
        LessonSession.student_id == student.id,
        LessonSession.lesson_id.in_([lid for _, lid, _ in rows]),
    ).order_by(LessonSession.started_at.desc(), LessonSession.id))).all()
    latest: dict[str, LessonSession] = {}
    for session in sessions:
        if session.state.get("explanation_only"):
            continue
        latest.setdefault(session.lesson_id, session)
    revisions = {r.objective_id: r for r in await db.scalars(select(RevisionItem).where(
        RevisionItem.student_id == student.id, RevisionItem.objective_id.in_(ids)))}
    prerequisites: dict[str, set[str]] = {}
    for oid, prerequisite in await db.execute(select(
        ObjectivePrerequisite.objective_id, ObjectivePrerequisite.prerequisite_id
    ).where(ObjectivePrerequisite.objective_id.in_(ids))):
        prerequisites.setdefault(oid, set()).add(prerequisite)
    now = datetime.now(UTC)
    skills: list[Skill] = []
    candidates: list[tuple[int, datetime, int, Activity]] = []
    ordered = sorted(rows, key=lambda row: row[2] != student.learning_priority)
    for position, (objective, lesson_id, subject) in enumerate(ordered):
        previous = latest.get(lesson_id)
        is_mastered = objective.id in mastered
        available = required <= kinds.get(objective.id, set())
        followup = None
        if previous and not is_mastered:
            # A saved completion schedules practice for the following day. A later session
            # replaces this checkpoint, so old practice reminders cannot accumulate.
            if previous.state.get("phase") == "SUMMARY" or (
                previous.status == "ended" and not previous.state.get("resume_phase")
            ):
                followup = (previous.ended_at or previous.started_at) + timedelta(days=1)
        skills.append(Skill(
            objective_id=objective.id, lesson_id=lesson_id, titles=objective.titles,
            subject=subject, available=available,
            state="mastered" if is_mastered else "practising" if previous else "new",
            followup_due_at=followup,
        ))
        if not available:
            continue
        activity = Activity(lesson_id=lesson_id, titles=objective.titles, subject=subject,
                            kind="learn", reason="next_skill")
        if previous and (previous.state.get("resume_phase") or (
            previous.status == "active" and previous.state.get("phase") != "SUMMARY"
        )):
            activity.kind, activity.reason = "resume", "unfinished"
            candidates.append((0, previous.started_at, position, activity))
            continue
        revision = revisions.get(objective.id)
        if is_mastered and revision and revision.due_at and revision.due_at <= now:
            activity.kind, activity.reason, activity.due_at = (
                "revision", "review_due", revision.due_at
            )
            candidates.append((1, revision.due_at, position, activity))
        elif followup and followup <= now:
            activity.kind, activity.reason, activity.due_at = "practice", "practice_due", followup
            candidates.append((2, followup, position, activity))
        elif not previous and prerequisites.get(objective.id, set()) <= mastered:
            candidates.append((3, now, position, activity))
    candidates.sort(key=lambda candidate: candidate[:3])
    return Journey(skills=skills, next_activity=candidates[0][3] if candidates else None)
