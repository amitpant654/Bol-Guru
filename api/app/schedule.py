"""Weekly schedules (AUTH-05) and confirmed schedule changes (SPEC §6.2, SCN-PARENT-02, ADR-0010).

- `replace` is the only writer of schedule slots. It closes the current rows (valid_to) instead
  of deleting them, so reports for past windows use the schedule that was in force then.
- `preview` writes only a preview row: a structured change, the before/after diff and an
  expiry. A newer preview for the same child supersedes older pending ones.
- `confirm` applies a preview only if it is in the caller's family, owned by the calling
  guardian, pending, unexpired and still based on the current schedule, AND an explicit
  confirmation exists: a tap on the dashboard, or the guardian's own latest provider input
  transcription being an affirmative and nothing else (numbers.strict_yes). The model's say-so
  is never enough. Every refusal is audit-logged with ids and a reason only.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit import audit
from app.authz import Principal, family_id_of
from app.grading.numbers import Lexicon, strict_yes
from app.models import SchedulePreview, ScheduleSlot, Student
from app.tutor.tools import LOW_CONFIDENCE_LOGPROB

PREVIEW_TTL = timedelta(minutes=15)  # owner decision 2026-11-28
MAX_SLOTS = 21
SubjectId = Literal["mathematics", "english", "science"]


class SlotIn(BaseModel):
    weekday: int = Field(ge=0, le=6, description="0 = Monday")
    start: time = Field(description="Local time in the student's profile timezone")
    duration_min: int = Field(ge=5, le=120)
    subject: SubjectId


class ChangeIn(BaseModel):
    """One structured change. `start` picks the existing slot when a day has several."""

    model_config = ConfigDict(extra="forbid")
    op: Literal["move", "add", "remove"]
    subject: SubjectId
    weekday: int = Field(
        ge=0, le=6, description="0 = Monday. The slot's current day (or new day for add)"
    )
    start: time | None = Field(
        default=None, description="Current start (or new start for add), local time"
    )
    to_weekday: int | None = Field(default=None, ge=0, le=6, description="move: the new day")
    to_start: time | None = Field(default=None, description="move: the new local start time")
    duration_min: int | None = Field(default=None, ge=5, le=120)


class ScheduleError(Exception):
    def __init__(self, code: str, message: str, candidates: list[dict[str, Any]] | None = None):
        super().__init__(message)
        self.code, self.message, self.candidates = code, message, candidates or []


class Denied(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class Heard:
    """The guardian's latest provider input transcription (never the model's words)."""

    text: str
    mean_logprob: float | None
    at: datetime | None  # when the guardian started speaking


def as_dict(s: SlotIn) -> dict[str, Any]:
    return {
        "weekday": s.weekday,
        "start": s.start.strftime("%H:%M"),
        "duration_min": s.duration_min,
        "subject": s.subject,
    }


def ordered(slots: list[SlotIn]) -> list[SlotIn]:
    return sorted(slots, key=lambda s: (s.weekday, s.start, s.subject))


def validate(student: Student, slots: list[SlotIn]) -> None:
    if len(slots) > MAX_SLOTS:
        raise ScheduleError("too_many_slots", f"At most {MAX_SLOTS} sessions a week")
    for slot in slots:
        if slot.subject not in student.subjects:
            raise ScheduleError(
                "subject_not_taken", f"{slot.subject} is not one of this child's subjects"
            )
    by_day = ordered(slots)
    for a, b in zip(by_day, by_day[1:], strict=False):
        a_end = a.start.hour * 60 + a.start.minute + a.duration_min
        if a.weekday == b.weekday and a_end > b.start.hour * 60 + b.start.minute:
            raise ScheduleError("overlap", "Schedule slots overlap")


async def current(db: AsyncSession, student_id: uuid.UUID) -> list[ScheduleSlot]:
    rows = await db.scalars(
        select(ScheduleSlot)
        .where(ScheduleSlot.student_id == student_id, ScheduleSlot.valid_to.is_(None))
        .order_by(ScheduleSlot.weekday, ScheduleSlot.local_start_time)
    )
    return list(rows)


def slot_in(s: ScheduleSlot) -> SlotIn:
    return SlotIn(
        weekday=s.weekday,
        start=s.local_start_time,
        duration_min=s.duration_min,
        subject=s.subject,
    )


async def replace(
    db: AsyncSession,
    principal: Principal,
    student: Student,
    slots: list[SlotIn],
    now: datetime,
    keep_preview: uuid.UUID | None = None,
) -> None:
    """The only schedule writer. The caller commits."""
    validate(student, slots)
    await db.execute(
        update(ScheduleSlot)
        .where(ScheduleSlot.student_id == student.id, ScheduleSlot.valid_to.is_(None))
        .values(valid_to=now)
    )
    for slot in slots:
        db.add(
            ScheduleSlot(
                student_id=student.id,
                weekday=slot.weekday,
                local_start_time=slot.start,
                duration_min=slot.duration_min,
                subject=slot.subject,
                valid_from=now,
            )
        )
    # Previews built on the old schedule can no longer be applied.
    stale = update(SchedulePreview).where(
        SchedulePreview.student_id == student.id, SchedulePreview.status == "pending"
    )
    if keep_preview is not None:
        stale = stale.where(SchedulePreview.id != keep_preview)
    await db.execute(stale.values(status="stale"))
    audit(db, principal, "schedule.replaced", "student", str(student.id), {"slots": len(slots)})


def apply_change(slots: list[SlotIn], change: ChangeIn) -> list[SlotIn]:
    if change.op == "add":
        if change.start is None:
            raise ScheduleError("missing_field", "add needs start")
        new = SlotIn(
            weekday=change.weekday,
            start=change.start,
            duration_min=change.duration_min or 30,
            subject=change.subject,
        )
        return ordered([*slots, new])
    matches = [
        s
        for s in slots
        if s.subject == change.subject
        and s.weekday == change.weekday
        and (change.start is None or s.start == change.start)
    ]
    if not matches:
        raise ScheduleError("slot_not_found", "No such session in the current schedule")
    if len(matches) > 1:
        raise ScheduleError(
            "ambiguous_slot",
            "Several sessions match; say which start time",
            [as_dict(s) for s in matches],
        )
    old = matches[0]
    rest = [s for s in slots if s is not old]
    if change.op == "remove":
        return ordered(rest)
    if change.to_weekday is None and change.to_start is None and change.duration_min is None:
        raise ScheduleError("missing_field", "move needs to_weekday, to_start or duration_min")
    moved = SlotIn(
        weekday=old.weekday if change.to_weekday is None else change.to_weekday,
        start=change.to_start or old.start,
        duration_min=change.duration_min or old.duration_min,
        subject=old.subject,
    )
    return ordered([*rest, moved])


async def preview(
    db: AsyncSession,
    principal: Principal,
    student: Student,
    change: ChangeIn,
    parent_session_id: uuid.UUID | None,
    now: datetime | None = None,
) -> SchedulePreview:
    """Writes nothing but the preview row (and supersedes older pending ones). Caller commits."""
    now = now or datetime.now(UTC)
    assert principal.user_id is not None
    before = [slot_in(s) for s in await current(db, student.id)]
    after = apply_change(before, change)
    validate(student, after)
    await db.execute(
        update(SchedulePreview)
        .where(SchedulePreview.student_id == student.id, SchedulePreview.status == "pending")
        .values(status="superseded")
    )
    row = SchedulePreview(
        family_id=family_id_of(principal),
        guardian_user_id=principal.user_id,
        student_id=student.id,
        parent_session_id=parent_session_id,
        change=change.model_dump(mode="json"),
        before=[as_dict(s) for s in before],
        after=[as_dict(s) for s in after],
        created_at=now,
        expires_at=now + PREVIEW_TTL,
    )
    db.add(row)
    await db.flush()
    audit(
        db,
        principal,
        "schedule_preview.created",
        "student",
        str(student.id),
        {"preview_id": str(row.id), "op": change.op},
    )
    return row


def preview_out(p: SchedulePreview) -> dict[str, Any]:
    return {
        "preview_id": str(p.id),
        "child_id": str(p.student_id),
        "change": p.change,
        "before": p.before,
        "after": p.after,
        "removed": [s for s in p.before if s not in p.after],
        "added": [s for s in p.after if s not in p.before],
        "status": p.status,
        "expires_at": p.expires_at.isoformat(),
    }


async def pending(
    db: AsyncSession, principal: Principal, student_id: uuid.UUID, now: datetime
) -> SchedulePreview | None:
    return await db.scalar(
        select(SchedulePreview).where(
            SchedulePreview.family_id == family_id_of(principal),
            SchedulePreview.student_id == student_id,
            SchedulePreview.status == "pending",
            SchedulePreview.expires_at > now,
        )
    )


async def confirm(
    db: AsyncSession,
    principal: Principal,
    preview_id: uuid.UUID,
    via: Literal["tap", "voice"],
    heard: Heard | None,
    lex: Lexicon | None,
    now: datetime | None = None,
) -> SchedulePreview:
    """Apply a preview, or raise Denied after committing an audit row for the refusal."""
    now = now or datetime.now(UTC)
    p = await db.scalar(
        select(SchedulePreview).where(
            SchedulePreview.id == preview_id,
            SchedulePreview.family_id == family_id_of(principal),
        )
    )

    async def deny(reason: str) -> Denied:
        await db.rollback()
        audit(
            db,
            principal,
            "schedule_preview.denied",
            "schedule_preview",
            str(preview_id),
            {"reason": reason, "via": via},
        )
        await db.commit()
        return Denied(reason)

    if p is None:
        raise await deny("not_found")
    if p.guardian_user_id != principal.user_id:
        raise await deny("wrong_guardian")
    if p.status != "pending":
        raise await deny("already_confirmed" if p.status == "confirmed" else p.status)
    if now >= p.expires_at:
        raise await deny("expired")
    student = await db.get(Student, p.student_id)
    assert student is not None
    if [as_dict(slot_in(s)) for s in await current(db, student.id)] != p.before:
        p.status = "stale"
        await db.commit()
        raise await deny("stale")
    if via == "voice":
        if (
            heard is None
            or lex is None
            or heard.at is None
            or heard.at < p.created_at
            or (heard.mean_logprob is not None and heard.mean_logprob < LOW_CONFIDENCE_LOGPROB)
            or not strict_yes(heard.text, lex)
        ):
            raise await deny("unconfirmed")
    await replace(db, principal, student, [SlotIn.model_validate(s) for s in p.after], now, p.id)
    p.status, p.confirmed_at, p.confirmed_via = "confirmed", now, via
    audit(db, principal, "schedule_preview.confirmed", "schedule_preview", str(p.id), {"via": via})
    await db.commit()
    return p
