"""Routes for a student-scoped (kid mode) session. Phase 1: profile plus a read-only preview of
authored material. Lessons, questions and grading arrive with the engine in Phase 2."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.authz import Principal, load_student, require
from app.config import settings
from app.content.serve import DRAFT_BADGE, ServedItem, served_items, supported_locales
from app.deps import get_db
from app.models import Chapter, Objective, Textbook, Topic
from app.tutor import revision

router = APIRouter(prefix="/api/student", tags=["student"])
StudentP = Annotated[Principal, Depends(require("student"))]
Db = Annotated[AsyncSession, Depends(get_db)]


class ObjectiveRef(BaseModel):
    id: str
    titles: dict[str, str]


class ChapterRef(BaseModel):
    id: str
    subject: str
    textbook_title: str | None
    number: int | None
    title: str | None
    objectives: list[ObjectiveRef]


class RevisionDue(BaseModel):
    objective_id: str
    lesson_id: str
    titles: dict[str, str]
    due_at: datetime


class StudentHome(BaseModel):
    display_name: str
    grade: int
    preferred_locale: str
    supported_locales: list[str]
    content_serve_mode: str
    draft_badge: str
    chapters: list[ChapterRef]
    revision_due: list[RevisionDue] = []  # ENG-07: surfaces at the next visit


class Material(BaseModel):
    objective_id: str
    locale: str
    draft_badge: str
    items: list[ServedItem]


@router.get("/me")
async def student_home(principal: StudentP, db: Db) -> StudentHome:
    assert principal.student_id is not None
    student = await load_student(db, principal, principal.student_id)
    rows = await db.execute(
        select(Chapter, Textbook, Topic, Objective)
        .join(Textbook, Textbook.id == Chapter.textbook_id)
        .join(Topic, Topic.chapter_id == Chapter.id)
        .join(Objective, Objective.topic_id == Topic.id)
        .where(Textbook.grade_id == student.grade, Textbook.subject_id.in_(student.subjects))
        .order_by(Chapter.id, Topic.position, Objective.position)
    )
    chapters: dict[str, ChapterRef] = {}
    titles: dict[str, dict[str, str]] = {}
    for chapter, book, _topic, objective in rows:
        ref = chapters.setdefault(
            chapter.id,
            ChapterRef(
                id=chapter.id,
                subject=book.subject_id,
                textbook_title=book.title,
                number=chapter.number,
                title=chapter.title,
                objectives=[],
            ),
        )
        ref.objectives.append(ObjectiveRef(id=objective.id, titles=objective.titles))
        titles[objective.id] = objective.titles
    return StudentHome(
        display_name=student.display_name,
        grade=student.grade,
        preferred_locale=student.preferred_locale,
        supported_locales=await supported_locales(db),
        content_serve_mode=settings.content_serve_mode,
        draft_badge=DRAFT_BADGE,
        chapters=list(chapters.values()),
        revision_due=[
            RevisionDue(
                objective_id=r.objective_id,
                lesson_id=f"{r.objective_id}.lesson",
                titles=titles.get(r.objective_id, {}),
                due_at=r.due_at,
            )
            for r in await revision.due(db, student.id, revision.utcnow())
            if r.due_at is not None
        ],
    )


@router.get("/material/{objective_id}")
async def material(objective_id: str, locale: str, principal: StudentP, db: Db) -> Material:
    assert principal.student_id is not None
    student = await load_student(db, principal, principal.student_id)
    supported = await supported_locales(db)
    if locale not in supported:
        raise HTTPException(422, {"error": "unsupported_locale", "supported": supported})
    row = await db.execute(
        select(Objective.id)
        .join(Topic, Topic.id == Objective.topic_id)
        .join(Chapter, Chapter.id == Topic.chapter_id)
        .join(Textbook, Textbook.id == Chapter.textbook_id)
        .where(
            Objective.id == objective_id,
            Textbook.grade_id == student.grade,
            Textbook.subject_id.in_(student.subjects),
        )
    )
    if row.first() is None:
        raise HTTPException(404, "Not found")
    return Material(
        objective_id=objective_id,
        locale=locale,
        draft_badge=DRAFT_BADGE,
        items=await served_items(db, objective_id, locale),
    )
