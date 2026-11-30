"""Routes for a student-scoped (kid mode) session. Phase 1: profile plus a read-only preview of
authored material. Lessons, questions and grading arrive with the engine in Phase 2."""

import asyncio
import re
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession

from app.authz import Principal, load_student, require
from app.config import settings
from app.content.serve import DRAFT_BADGE, ServedItem, served_items, supported_locales
from app.deps import get_db
from app.models import (
    Attempt,
    Chapter,
    ContentItem,
    LessonSession,
    Objective,
    ObjectiveCompletion,
    ObjectiveMastery,
    RevisionItem,
    Textbook,
    Topic,
)
from app.ratelimit import throttle
from app.tutor import journey as learning_journey
from app.tutor import mastery, revision, service
from app.tutor.engagement import AnswerActivity, Engagement, summarize

router = APIRouter(
    prefix="/api/student", tags=["student"], dependencies=[Depends(throttle("student", 120))]
)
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
    journey: learning_journey.Journey
    revision_due: list[RevisionDue] = []  # ENG-07: surfaces at the next visit


class Material(BaseModel):
    objective_id: str
    locale: str
    draft_badge: str
    items: list[ServedItem]
    blocks: list[service.Block] = []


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
        journey=await learning_journey.build(db, student),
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


class Preferences(BaseModel):
    preferred_locale: str = Field(max_length=16)


@router.patch("/preferences")
async def preferences(body: Preferences, principal: StudentP, db: Db) -> Preferences:
    assert principal.student_id is not None
    if body.preferred_locale not in await supported_locales(db):
        raise HTTPException(422, {"error": "unsupported_locale"})
    student = await load_student(db, principal, principal.student_id)
    student.preferred_locale = body.preferred_locale
    await db.commit()
    return body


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
    items = await served_items(db, objective_id, locale)
    teaching = [item for item in items if item.kind in {"explanation_step", "worked_example"}]
    loaded = await service.load_items(db, [item.id for item in teaching], locale)
    return Material(
        objective_id=objective_id,
        locale=locale,
        draft_badge=DRAFT_BADGE,
        items=items,
        blocks=[service._block(loaded[item.id], locale) for item in teaching if item.id in loaded],
    )


# ---------------------------------------------------------------- Phase 3: progress, illustrations

ILLUSTRATION_NAME = re.compile(r"^[a-z0-9-]+\.svg$")
SVG_HEADERS = {
    # Static authored SVGs only (CONTENT-05); no scripts or external loads, ever.
    "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'",
    "X-Content-Type-Options": "nosniff",
    "Cache-Control": "private, max-age=3600",
}


class Completion(BaseModel):
    done: int
    total: int


class MasteryView(BaseModel):
    mastered: bool
    practice_correct: int
    practice_needed: int
    reasoning: str
    transfer: str


class RevisionView(BaseModel):
    step: int
    due_at: datetime | None
    last_reviewed_at: datetime | None = None
    last_correct: int | None = None
    last_total: int | None = None


class ObjectiveProgress(BaseModel):
    objective_id: str
    lesson_id: str
    titles: dict[str, str]
    completion: Completion
    mastery: MasteryView
    revision: RevisionView | None


@router.get("/activity")
async def activity(principal: StudentP, db: Db) -> Engagement:
    assert principal.student_id is not None
    student = await load_student(db, principal, principal.student_id)
    rows = await db.execute(
        select(Attempt.question_id, Attempt.verdict, Attempt.created_at)
        .where(Attempt.student_id == student.id, Attempt.purpose != "assessment")
    )
    answers = [AnswerActivity(question_id=q, verdict=v, created_at=at) for q, v, at in rows]
    mastered = await db.scalar(select(func.count()).select_from(ObjectiveMastery).where(
        ObjectiveMastery.student_id == student.id, ObjectiveMastery.mastered.is_(True)))
    return summarize(answers, int(mastered or 0), student.timezone, datetime.now(UTC))


@router.get("/progress")
async def progress(principal: StudentP, db: Db) -> list[ObjectiveProgress]:
    """CUR-05: completion (content covered) and mastery (verified evidence), side by side and
    never derived from each other. Read-only: nothing is recorded here."""
    assert principal.student_id is not None
    student = await load_student(db, principal, principal.student_id)
    rows = await db.execute(
        select(Objective)
        .join(Topic, Topic.id == Objective.topic_id)
        .join(Chapter, Chapter.id == Topic.chapter_id)
        .join(Textbook, Textbook.id == Chapter.textbook_id)
        .where(Textbook.grade_id == student.grade, Textbook.subject_id.in_(student.subjects))
        .order_by(Chapter.id, Topic.position, Objective.position)
    )
    objectives = [obj for (obj,) in rows]
    ids = [obj.id for obj in objectives]
    if not ids:
        return []
    # Batch each evidence type once. Keep every student filter and use the same pure
    # mastery rule as evaluate(record=False); a progress read never records mastery.
    totals = dict((await db.execute(
        select(ContentItem.objective_id, func.count())
        .where(ContentItem.objective_id.in_(ids), ContentItem.kind.in_(mastery.BLOCK_KINDS))
        .group_by(ContentItem.objective_id)
    )).all())
    completions = {c.objective_id: c for c in await db.scalars(
        select(ObjectiveCompletion).where(
            ObjectiveCompletion.student_id == student.id,
            ObjectiveCompletion.objective_id.in_(ids),
        )
    )}
    evidence: dict[str, list[mastery.Evidence]] = defaultdict(list)
    for attempt, objective_id in await db.execute(
        select(Attempt, ContentItem.objective_id)
        .join(ContentItem, ContentItem.id == Attempt.question_id)
        .where(Attempt.student_id == student.id, ContentItem.objective_id.in_(ids))
        .order_by(Attempt.created_at)
    ):
        evidence[objective_id].append(mastery.Evidence(
            str(attempt.id), attempt.question_id, attempt.purpose, attempt.verdict,
            attempt.grader, attempt.hints_used, attempt.independent,
        ))
    recorded = {m.objective_id: m.mastered for m in await db.scalars(
        select(ObjectiveMastery).where(
            ObjectiveMastery.student_id == student.id,
            ObjectiveMastery.objective_id.in_(ids),
        )
    )}
    revisions = {r.objective_id: r for r in await db.scalars(
        select(RevisionItem).where(
            RevisionItem.student_id == student.id, RevisionItem.objective_id.in_(ids),
        )
    )}
    # PostgreSQL DISTINCT ON returns only the latest revision for each lesson instead
    # of fetching all session histories or running a separate query per objective.
    latest = {s.lesson_id: s for s in await db.scalars(
        select(LessonSession).where(
            LessonSession.student_id == student.id,
            LessonSession.lesson_id.in_([f"{oid}.lesson" for oid in ids]),
            LessonSession.state["kind"].astext == "revision",
        ).ext(distinct_on(LessonSession.lesson_id))
        .order_by(LessonSession.lesson_id, LessonSession.started_at.desc())
    )}
    out: list[ObjectiveProgress] = []
    for obj in objectives:
        comp = completions.get(obj.id)
        report = mastery.rule(obj.id, obj.mastery or {}, evidence[obj.id])
        rev = revisions.get(obj.id)
        last_revision = latest.get(f"{obj.id}.lesson")
        results = last_revision.state.get("test_results", []) if last_revision else []
        out.append(
            ObjectiveProgress(
                objective_id=obj.id,
                lesson_id=f"{obj.id}.lesson",
                titles=obj.titles,
                completion=Completion(
                    done=comp.blocks_completed if comp else 0, total=int(totals.get(obj.id, 0))
                ),
                mastery=MasteryView(
                    mastered=bool(recorded.get(obj.id, False)),
                    practice_correct=report.practice_correct,
                    practice_needed=report.practice_needed,
                    reasoning=report.reasoning,
                    transfer=report.transfer,
                ),
                revision=RevisionView(
                    step=rev.step, due_at=rev.due_at, last_reviewed_at=rev.last_reviewed_at,
                    last_correct=(
                        sum(r["verdict"] == "correct" for r in results) if results else None
                    ),
                    last_total=len(results) if results else None,
                ) if rev else None,
            )
        )
    return out


@router.get("/illustrations/{name}")
async def illustration(name: str, principal: StudentP, db: Db) -> Response:
    """Serve an authored illustration, only if a content item references it."""
    if not ILLUSTRATION_NAME.match(name):
        raise HTTPException(404, "Not found")
    referenced = await db.scalar(
        select(ContentItem.id)
        .where(ContentItem.structure["illustration"]["file"].astext == name)
        .limit(1)
    )
    data = await asyncio.to_thread(_read_illustration, name) if referenced else None
    if data is None:
        raise HTTPException(404, "Not found")
    return Response(data, media_type="image/svg+xml", headers=SVG_HEADERS)


def _read_illustration(name: str) -> bytes | None:
    path = next(Path(settings.content_dir).glob(f"**/illustrations/{name}"), None)
    return path.read_bytes() if path else None
