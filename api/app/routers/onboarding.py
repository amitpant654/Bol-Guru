"""A parent's resumable first-child setup. Drafts never store passwords."""

import uuid
from datetime import UTC, datetime, time
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit import audit
from app.authz import Principal, family_id_of, require
from app.config import settings
from app.deps import get_db
from app.models import OnboardingDraft, Student
from app.ratelimit import throttle
from app.routers.students import StudentIn, _require_consent, create_student_record
from app.schedule import ScheduleError, SlotIn, SubjectId, replace, validate

router = APIRouter(
    prefix="/api/onboarding",
    tags=["onboarding"],
    dependencies=[Depends(throttle("onboarding", 180))],
)
Guardian = Annotated[Principal, Depends(require("guardian"))]
Db = Annotated[AsyncSession, Depends(get_db)]


class Choices(BaseModel):
    model_config = ConfigDict(extra="forbid")
    display_name: str = Field(default="", max_length=60)
    grade: Literal[6] | None = None
    subjects: list[SubjectId] = Field(default_factory=list, max_length=3)
    preferred_locale: Literal["en-IN", "hi-IN"] | None = None
    goals: list[Annotated[str, Field(max_length=200)]] = Field(default_factory=list, max_length=5)
    learning_priority: SubjectId | None = None
    schedule: list[SlotIn] = Field(default_factory=list, max_length=21)
    schedule_customized: bool = False
    username: str = Field(default="", max_length=32)


class DraftOut(BaseModel):
    step: int
    version: int
    data: Choices
    schedule_confirmed: bool
    completed: bool
    child_id: uuid.UUID | None
    timezone: str


class SaveDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = Field(ge=1)
    step: int = Field(ge=1, le=6)
    data: Choices
    confirm_schedule: bool = False


class Complete(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = Field(ge=1)
    password: str = Field(min_length=10, max_length=200)


def suggested_schedule(subjects: list[SubjectId]) -> list[SlotIn]:
    if not subjects:
        return []
    return [
        SlotIn(weekday=day, start=time(17), duration_min=20, subject=subjects[i % len(subjects)])
        for i, day in enumerate([0, 2, 4])
    ]


def schedule_valid(data: Choices) -> bool:
    if not data.schedule:
        return False
    try:
        validate(Student(subjects=data.subjects), data.schedule)
    except ScheduleError:
        return False
    return all(s.start.hour * 60 + s.start.minute + s.duration_min <= 1440 for s in data.schedule)


def earliest_step(data: Choices, confirmed: bool) -> int:
    if not data.display_name.strip():
        return 1
    if data.grade != 6:
        return 2
    if not data.subjects:
        return 3
    if data.preferred_locale is None:
        return 4
    if not confirmed or not schedule_valid(data):
        return 5
    return 6


async def load(db: AsyncSession, principal: Principal) -> OnboardingDraft:
    draft = await db.scalar(
        select(OnboardingDraft)
        .where(
            OnboardingDraft.guardian_user_id == principal.user_id,
            OnboardingDraft.family_id == family_id_of(principal),
        )
        .with_for_update()
    )
    if draft is None:
        raise HTTPException(404, "No onboarding in progress")
    return draft


def out(draft: OnboardingDraft) -> DraftOut:
    data = Choices.model_validate(draft.data.get("choices", {}))
    confirmed = bool(draft.data.get("schedule_confirmed"))
    return DraftOut(
        step=min(draft.step, earliest_step(data, confirmed)),
        version=draft.version,
        data=data,
        schedule_confirmed=confirmed,
        completed=draft.completed,
        child_id=draft.completed_student_id,
        timezone=settings.app_timezone,
    )


@router.get("")
async def get_draft(principal: Guardian, db: Db) -> DraftOut:
    return out(await load(db, principal))


@router.patch("")
async def save_draft(body: SaveDraft, principal: Guardian, db: Db) -> DraftOut:
    await _require_consent(db, principal)
    draft = await load(db, principal)
    if draft.completed:
        raise HTTPException(409, "Setup is already complete")
    if draft.version != body.version:
        raise HTTPException(409, "Setup changed in another tab. Reload saved setup to continue.")
    data = body.data.model_copy(deep=True)
    data.subjects = list(dict.fromkeys(data.subjects))
    if data.learning_priority not in data.subjects:
        data.learning_priority = None
    if not data.schedule_customized:
        data.schedule = suggested_schedule(data.subjects)
    old = Choices.model_validate(draft.data.get("choices", {}))
    unchanged = (
        old.subjects == data.subjects and old.schedule == data.schedule and old.grade == data.grade
    )
    confirmed = bool(draft.data.get("schedule_confirmed")) and unchanged
    if body.confirm_schedule:
        if earliest_step(data, True) < 6:
            raise HTTPException(422, "Complete the profile and choose a valid schedule first.")
        confirmed = True
    draft.data = {"choices": data.model_dump(mode="json"), "schedule_confirmed": confirmed}
    draft.step = min(body.step, earliest_step(data, confirmed))
    draft.version += 1
    await db.commit()
    return out(draft)


@router.post("/complete")
async def complete(body: Complete, principal: Guardian, db: Db) -> DraftOut:
    await _require_consent(db, principal)
    draft = await load(db, principal)
    if draft.completed:
        return out(draft)
    if draft.version != body.version:
        raise HTTPException(409, "Setup changed in another tab. Reload saved setup to continue.")
    data = Choices.model_validate(draft.data.get("choices", {}))
    if earliest_step(data, bool(draft.data.get("schedule_confirmed"))) < 6:
        raise HTTPException(422, "Complete every step and confirm the schedule before finishing.")
    try:
        profile = StudentIn.model_validate(
            {
                **data.model_dump(exclude={"schedule", "schedule_customized"}),
                "password": body.password,
                "synthetic": True,
            }
        )
    except ValidationError as exc:
        raise HTTPException(422, exc.errors(include_input=False, include_context=False)) from exc
    try:
        student = await create_student_record(profile, principal, db)
        await replace(db, principal, student, data.schedule, datetime.now(UTC))
        draft.completed, draft.completed_student_id = True, student.id
        draft.version += 1
        audit(db, principal, "onboarding.completed", "student", str(student.id))
        await db.commit()
    except ScheduleError as exc:
        await db.rollback()
        raise HTTPException(422, exc.message) from exc
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(409, "That child username is already in use. Choose another.") from exc
    return out(draft)
