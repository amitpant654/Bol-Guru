"""Guardian-managed synthetic child profiles, schedules, student sessions and deletion.

AUTH-03, AUTH-05, AUTH-06, SAFE-01, SAFE-03. All queries go through app.authz scoping.
"""

import uuid
from datetime import time
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field, field_validator
from redis.asyncio import Redis
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit import audit
from app.authz import Principal, family_id_of, load_student, require, students_query
from app.config import settings
from app.consent import CONSENT_VERSION
from app.content.serve import supported_locales
from app.deps import get_db, get_redis
from app.models import Consent, ScheduleSlot, Student
from app.routers.auth import set_session

router = APIRouter(prefix="/api/students", tags=["students"])
Guardian = Annotated[Principal, Depends(require("guardian"))]
Db = Annotated[AsyncSession, Depends(get_db)]

SubjectId = Literal["mathematics", "english", "science"]
SAFE01_MESSAGE = "Real child data is blocked until a compliance sign-off exists (SAFE-01)"


class SlotIn(BaseModel):
    weekday: int = Field(ge=0, le=6, description="0 = Monday")
    start: time = Field(description="Local time in the student's profile timezone")
    duration_min: int = Field(ge=5, le=120)
    subject: SubjectId


class SlotOut(SlotIn):
    id: uuid.UUID


class StudentIn(BaseModel):
    display_name: str = Field(min_length=1, max_length=60)
    grade: int = Field(ge=4, le=10)
    subjects: list[SubjectId] = Field(min_length=1, max_length=3)
    preferred_locale: str
    goals: list[Annotated[str, Field(max_length=200)]] = Field(default_factory=list, max_length=5)
    synthetic: bool = True

    @field_validator("display_name")
    @classmethod
    def strip(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("display name is empty")
        return v.strip()

    @field_validator("subjects")
    @classmethod
    def unique(cls, v: list[SubjectId]) -> list[SubjectId]:
        return sorted(set(v))


class StudentPatch(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=60)
    grade: int | None = Field(default=None, ge=4, le=10)
    subjects: list[SubjectId] | None = Field(default=None, min_length=1, max_length=3)
    preferred_locale: str | None = None
    goals: list[Annotated[str, Field(max_length=200)]] | None = Field(default=None, max_length=5)
    synthetic: bool | None = None


class StudentOut(BaseModel):
    id: uuid.UUID
    display_name: str
    grade: int
    subjects: list[str]
    preferred_locale: str
    goals: list[str]
    timezone: str
    synthetic: bool
    schedule: list[SlotOut]


async def _out(db: AsyncSession, s: Student) -> StudentOut:
    slots = (
        await db.scalars(
            select(ScheduleSlot)
            .where(ScheduleSlot.student_id == s.id)
            .order_by(ScheduleSlot.weekday, ScheduleSlot.local_start_time)
        )
    ).all()
    return StudentOut(
        id=s.id,
        display_name=s.display_name,
        grade=s.grade,
        subjects=s.subjects,
        preferred_locale=s.preferred_locale,
        goals=s.goals,
        timezone=s.timezone,
        synthetic=s.synthetic,
        schedule=[
            SlotOut(
                id=x.id,
                weekday=x.weekday,
                start=x.local_start_time,
                duration_min=x.duration_min,
                subject=x.subject,
            )
            for x in slots
        ],
    )


async def _check_locale(db: AsyncSession, locale: str) -> None:
    supported = await supported_locales(db)
    if locale not in supported:
        raise HTTPException(
            422,
            {
                "error": "unsupported_locale",
                "supported": supported,
                "message": f"{locale} is not supported yet. Choose one of: {', '.join(supported)}.",
            },
        )


async def _require_consent(db: AsyncSession, principal: Principal) -> None:
    ok = await db.scalar(
        select(func.count())
        .select_from(Consent)
        .where(Consent.family_id == family_id_of(principal), Consent.version == CONSENT_VERSION)
    )
    if not ok:
        raise HTTPException(409, {"error": "consent_required", "version": CONSENT_VERSION})


@router.get("")
async def list_students(principal: Guardian, db: Db) -> list[StudentOut]:
    rows = (await db.scalars(students_query(principal).order_by(Student.created_at))).all()
    return [await _out(db, s) for s in rows]


@router.post("", status_code=201)
async def create_student(body: StudentIn, principal: Guardian, db: Db) -> StudentOut:
    if not body.synthetic:
        raise HTTPException(403, SAFE01_MESSAGE)
    await _require_consent(db, principal)
    await _check_locale(db, body.preferred_locale)
    student = Student(
        family_id=family_id_of(principal),
        display_name=body.display_name,
        grade=body.grade,
        subjects=list(body.subjects),
        preferred_locale=body.preferred_locale,
        goals=body.goals,
        timezone=settings.app_timezone,
        synthetic=True,
    )
    db.add(student)
    await db.flush()
    audit(db, principal, "student.created", "student", str(student.id))
    await db.commit()
    return await _out(db, student)


@router.get("/{student_id}")
async def get_student(student_id: uuid.UUID, principal: Guardian, db: Db) -> StudentOut:
    return await _out(db, await load_student(db, principal, student_id))


@router.patch("/{student_id}")
async def update_student(
    student_id: uuid.UUID, body: StudentPatch, principal: Guardian, db: Db
) -> StudentOut:
    student = await load_student(db, principal, student_id)
    if body.synthetic is False:
        raise HTTPException(403, SAFE01_MESSAGE)
    if body.preferred_locale is not None:
        await _check_locale(db, body.preferred_locale)
    changes = body.model_dump(exclude_unset=True, exclude={"synthetic"})
    if "display_name" in changes and changes["display_name"] is not None:
        changes["display_name"] = changes["display_name"].strip()
    for field, value in changes.items():
        if value is not None:
            setattr(student, field, sorted(set(value)) if field == "subjects" else value)
    audit(db, principal, "student.updated", "student", str(student.id), {"fields": sorted(changes)})
    await db.commit()
    return await _out(db, student)


@router.put("/{student_id}/schedule")
async def set_schedule(
    student_id: uuid.UUID,
    slots: Annotated[list[SlotIn], Field(max_length=21)],
    principal: Guardian,
    db: Db,
) -> StudentOut:
    student = await load_student(db, principal, student_id)
    for slot in slots:
        if slot.subject not in student.subjects:
            raise HTTPException(422, f"{slot.subject} is not one of this child's subjects")
    by_day = sorted(slots, key=lambda s: (s.weekday, s.start))
    for a, b in zip(by_day, by_day[1:], strict=False):
        a_end = a.start.hour * 60 + a.start.minute + a.duration_min
        if a.weekday == b.weekday and a_end > b.start.hour * 60 + b.start.minute:
            raise HTTPException(422, "Schedule slots overlap")
    await db.execute(delete(ScheduleSlot).where(ScheduleSlot.student_id == student.id))
    for slot in slots:
        db.add(
            ScheduleSlot(
                student_id=student.id,
                weekday=slot.weekday,
                local_start_time=slot.start,
                duration_min=slot.duration_min,
                subject=slot.subject,
            )
        )
    audit(db, principal, "schedule.replaced", "student", str(student.id), {"slots": len(slots)})
    await db.commit()
    return await _out(db, student)


@router.delete("/{student_id}", status_code=204)
async def delete_student(
    student_id: uuid.UUID,
    principal: Guardian,
    db: Db,
    redis: Annotated[Redis, Depends(get_redis)],
) -> None:
    """SAFE-03: hard delete across tables (ON DELETE CASCADE) and caches. The audit row holds
    only the id, never the name."""
    student = await load_student(db, principal, student_id)
    await db.delete(student)
    audit(db, principal, "student.deleted", "student", str(student_id))
    await db.commit()
    async for key in redis.scan_iter(match=f"student:{student_id}:*"):
        await redis.delete(key)


@router.post("/{student_id}/session", status_code=201)
async def start_student_session(
    student_id: uuid.UUID, response: Response, principal: Guardian, db: Db
) -> dict[str, str]:
    """AUTH-03 kid mode: replaces the guardian session with a student-scoped one. The
    guardian signs in again to leave kid mode (docs/decisions/0005-auth-and-sessions.md)."""
    student = await load_student(db, principal, student_id)
    await _require_consent(db, principal)
    audit(db, principal, "student_session.started", "student", str(student.id))
    await db.commit()
    set_session(response, student.id, "student", student.family_id, settings.student_session_hours)
    return {"status": "student_session_started"}
