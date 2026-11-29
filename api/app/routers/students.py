"""Guardian-managed synthetic child profiles, schedules, student sessions and deletion.

AUTH-03, AUTH-05, AUTH-06, SAFE-01, SAFE-03. All queries go through app.authz scoping.
"""

import json
import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from redis.asyncio import Redis
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit import audit
from app.authz import Principal, family_id_of, load_student, require, students_query
from app.config import settings
from app.consent import CONSENT_VERSION
from app.content.serve import supported_locales
from app.deps import get_db, get_redis
from app.models import Consent, LessonSession, Student
from app.ratelimit import throttle
from app.schedule import ScheduleError, SlotIn, SubjectId, current, replace
from app.security import ChildUsername, hash_password

router = APIRouter(
    prefix="/api/students", tags=["students"], dependencies=[Depends(throttle("students", 120))]
)
Guardian = Annotated[Principal, Depends(require("guardian"))]
Db = Annotated[AsyncSession, Depends(get_db)]

SAFE01_MESSAGE = "Real child data is blocked until a compliance sign-off exists (SAFE-01)"


class SlotOut(SlotIn):
    id: uuid.UUID


class StudentIn(BaseModel):
    display_name: str = Field(min_length=1, max_length=60)
    username: ChildUsername  # ADR-0012: the child's own sign-in
    password: str = Field(min_length=10, max_length=200)
    grade: int = Field(ge=4, le=10)
    subjects: list[SubjectId] = Field(min_length=1, max_length=3)
    preferred_locale: str = Field(max_length=16)
    goals: list[Annotated[str, Field(max_length=200)]] = Field(default_factory=list, max_length=5)
    learning_priority: SubjectId | None = None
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


class LoginIn(BaseModel):
    """Set or reset the child's sign-in. A reset ends the child's open sessions."""

    username: ChildUsername | None = None
    password: str | None = Field(default=None, min_length=10, max_length=200)


class StudentPatch(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=60)
    grade: int | None = Field(default=None, ge=4, le=10)
    subjects: list[SubjectId] | None = Field(default=None, min_length=1, max_length=3)
    preferred_locale: str | None = Field(default=None, max_length=16)
    goals: list[Annotated[str, Field(max_length=200)]] | None = Field(default=None, max_length=5)
    learning_priority: SubjectId | None = None
    synthetic: bool | None = None


class StudentOut(BaseModel):
    id: uuid.UUID
    display_name: str
    grade: int
    subjects: list[str]
    preferred_locale: str = Field(max_length=16)
    goals: list[str]
    learning_priority: str | None = None
    timezone: str
    synthetic: bool
    username: str | None  # never the password
    can_sign_in: bool
    schedule: list[SlotOut]


async def _out(db: AsyncSession, s: Student) -> StudentOut:
    slots = await current(db, s.id)
    return StudentOut(
        id=s.id,
        display_name=s.display_name,
        grade=s.grade,
        subjects=s.subjects,
        preferred_locale=s.preferred_locale,
        goals=s.goals,
        learning_priority=s.learning_priority,
        timezone=s.timezone,
        synthetic=s.synthetic,
        username=s.username,
        can_sign_in=bool(s.username and s.password_hash),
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


async def create_student_record(
    body: StudentIn, principal: Principal, db: AsyncSession
) -> Student:
    """Validate and stage a child; the caller owns the transaction."""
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
        learning_priority=body.learning_priority,
        timezone=settings.app_timezone,
        synthetic=True,
        username=body.username,
        password_hash=hash_password(body.password),
    )
    await _username_free(db, body.username)
    db.add(student)
    await db.flush()
    audit(db, principal, "student.created", "student", str(student.id))
    return student


@router.post("", status_code=201)
async def create_student(body: StudentIn, principal: Guardian, db: Db) -> StudentOut:
    student = await create_student_record(body, principal, db)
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
        if value is not None or field == "learning_priority":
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
    try:
        await replace(db, principal, student, slots, datetime.now(UTC))
    except ScheduleError as exc:
        raise HTTPException(422, exc.message) from exc
    await db.commit()
    return await _out(db, student)


@router.delete("/{student_id}", status_code=204)
async def delete_student(
    student_id: uuid.UUID,
    principal: Guardian,
    db: Db,
    redis: Annotated[Redis, Depends(get_redis)],
) -> None:
    """SAFE-03: hard delete across tables (ON DELETE CASCADE) and caches, and any live voice
    call is hung up. The audit row holds only the id, never the name."""
    student = await load_student(db, principal, student_id)
    live = list(
        await db.scalars(
            select(LessonSession.id).where(
                LessonSession.student_id == student.id,
                LessonSession.call_id.is_not(None),
                LessonSession.status != "ended",
            )
        )
    )
    await db.delete(student)
    audit(db, principal, "student.deleted", "student", str(student_id))
    await db.commit()
    for sid in live:  # the worker hangs up (app/voice/sideband.py _commands)
        await redis.publish(f"voice:{sid}:cmd", json.dumps({"action": "stop"}))
    for pattern in (f"student:{student_id}:*", f"rl:*:{student_id}"):
        async for key in redis.scan_iter(match=pattern):
            await redis.delete(key)


async def _username_free(db: AsyncSession, username: str, keep: uuid.UUID | None = None) -> None:
    taken = await db.scalar(select(Student.id).where(Student.username == username))
    if taken is not None and taken != keep:
        raise HTTPException(409, "That username is already taken. Choose another.")


@router.put("/{student_id}/login")
async def set_login(
    student_id: uuid.UUID, body: LoginIn, principal: Guardian, db: Db
) -> StudentOut:
    """ADR-0012: the guardian sets or resets the child's own sign-in. Any change ends the
    child's open sessions (session_epoch). The audit row never holds the username or password."""
    student = await load_student(db, principal, student_id)
    if body.username is None and body.password is None:
        raise HTTPException(422, "Give a new username, a new password, or both")
    if body.username is not None:
        await _username_free(db, body.username, keep=student.id)
        student.username = body.username
    if body.password is not None:
        student.password_hash = hash_password(body.password)
    if student.username is None or student.password_hash is None:
        raise HTTPException(422, "Set both a username and a password so the child can sign in")
    student.session_epoch += 1
    audit(
        db,
        principal,
        "student.login_set",
        "student",
        str(student.id),
        {
            "username_changed": body.username is not None,
            "password_changed": body.password is not None,
        },
    )
    await db.commit()
    return await _out(db, student)
