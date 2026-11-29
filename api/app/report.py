"""Parent reports (RPT-01, RPT-02, ADR-0010): computed only from persisted rows.

The dashboard (GET /api/students/{id}/report) and the parent voice tool `get_child_report` both
call `build`, so their numbers are identical. Every figure carries its numerator, denominator,
time window and evidence. A zero denominator has `value=None`, shown as "no data yet", never 0%.

The window is whole local days [start 00:00, end+1 00:00) in the child's profile timezone,
clipped to now. Mastery never reverts (ENG-04), so "mastered by the window end" uses
`evidence.mastered_at`. Completion uses `block_views.first_shown_at`. Consistency counts
schedule slot occurrences that started inside the window and before now, using the schedule that
was valid at the time. A slot counts as attended when any lesson of that subject ran on its
local date (owner decision 2026-11-28), and each session counts toward at most one slot.
"""

import uuid
from collections import defaultdict
from datetime import UTC, date, datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Attempt,
    BlockView,
    Chapter,
    ContentItem,
    ContentVariant,
    Lesson,
    LessonSession,
    Objective,
    ObjectiveMastery,
    RevisionItem,
    ScheduleSlot,
    Student,
    Textbook,
    Topic,
)
from app.report_details import SubjectProgress, TestScore, build_details
from app.tutor.mastery import BLOCK_KINDS
from app.tutor.revision import mastered_at

MAX_DAYS = 366
GRADED = ("correct", "incorrect", "partial")
UNCHECKED = ("ungraded", "needs_confirmation")


class WindowError(ValueError):
    pass


class Window(BaseModel):
    start: date  # local, inclusive
    end: date  # local, inclusive
    timezone: str
    start_utc: datetime
    end_utc: datetime  # exclusive; clipped to now


# ponytail: every figure lists all its evidence (~0.5 MB JSON at 1,020 attempts, phase-6
# metrics); paginate evidence behind an endpoint if real histories get that big.
class Evidence(BaseModel):
    type: Literal["attempt", "block", "objective", "session", "slot"]
    id: str
    at: datetime | None = None
    detail: str = ""


class Figure(BaseModel):
    key: str
    label: str
    numerator: int
    denominator: int
    value: float | None  # numerator / denominator; None when the denominator is 0
    percent: int | None
    window: Window
    evidence: list[Evidence]


class Report(BaseModel):
    child_id: uuid.UUID
    grade: int
    subject: str | None
    window: Window
    generated_at: datetime
    figures: list[Figure]
    subjects: list[SubjectProgress] = []
    tests: list[TestScore] = []
    highlights: list[str] = []
    suggested_action: str = "Begin a lesson to build a learning record."


def window(tz_name: str, start: date, end: date, now: datetime) -> Window:
    if end < start:
        raise WindowError("window_end is before window_start")
    if (end - start).days >= MAX_DAYS:
        raise WindowError(f"window is longer than {MAX_DAYS} days")
    tz = ZoneInfo(tz_name)
    start_utc = datetime.combine(start, time(0), tz).astimezone(UTC)
    end_utc = datetime.combine(end + timedelta(days=1), time(0), tz).astimezone(UTC)
    return Window(
        start=start,
        end=end,
        timezone=tz_name,
        start_utc=start_utc,
        end_utc=max(start_utc, min(end_utc, now)),
    )


def figure(
    key: str, label: str, n: int, d: int, w: Window, evidence: list[Evidence] | None = None
) -> Figure:
    return Figure(
        key=key,
        label=label,
        numerator=n,
        denominator=d,
        value=round(n / d, 4) if d else None,
        percent=round(100 * n / d) if d else None,
        window=w,
        evidence=evidence or [],
    )


async def scope(
    db: AsyncSession, student: Student, subject: str | None
) -> dict[str, tuple[str, str]]:
    """objective id -> (subject, English title) for the child's grade and subject(s)."""
    subjects = [s for s in student.subjects if subject in (None, s)]
    rows = await db.execute(
        select(Objective.id, Textbook.subject_id, Objective.titles)
        .join(Topic, Topic.id == Objective.topic_id)
        .join(Chapter, Chapter.id == Topic.chapter_id)
        .join(Textbook, Textbook.id == Chapter.textbook_id)
        .where(Textbook.grade_id == student.grade, Textbook.subject_id.in_(subjects))
    )
    return {oid: (subj, titles.get("en-IN") or oid) for oid, subj, titles in rows}


async def build(
    db: AsyncSession,
    student: Student,
    subject: str | None,
    start: date,
    end: date,
    now: datetime | None = None,
) -> Report:
    now = now or datetime.now(UTC)
    w = window(student.timezone, start, end, now)
    objs = await scope(db, student, subject)
    ids = list(objs)
    figures: list[Figure] = []

    # ---- completion (CUR-05): content covered, never evidence of learning
    blocks = (
        await db.scalars(
            select(ContentItem.id).where(
                ContentItem.objective_id.in_(ids), ContentItem.kind.in_(BLOCK_KINDS)
            )
        )
    ).all()
    views = (
        await db.scalars(
            select(BlockView)
            .where(
                BlockView.student_id == student.id,
                BlockView.block_id.in_(blocks),
                BlockView.first_shown_at < w.end_utc,
            )
            .order_by(BlockView.first_shown_at)
        )
    ).all()
    figures.append(
        figure(
            "completion",
            "Lesson material covered (by the end of the window)",
            len(views),
            len(blocks),
            w,
            [Evidence(type="block", id=v.block_id, at=v.first_shown_at) for v in views],
        )
    )
    new_views = [v for v in views if v.first_shown_at >= w.start_utc]
    figures.append(
        figure(
            "completion_in_window",
            "Lesson material first covered in the window",
            len(new_views),
            len(blocks),
            w,
            [Evidence(type="block", id=v.block_id, at=v.first_shown_at) for v in new_views],
        )
    )

    # ---- verified mastery (ENG-04)
    rows = (
        await db.scalars(
            select(ObjectiveMastery).where(
                ObjectiveMastery.student_id == student.id,
                ObjectiveMastery.objective_id.in_(ids),
                ObjectiveMastery.mastered,
            )
        )
    ).all()
    when = {m.objective_id: (m, mastered_at(m)) for m in rows}
    by_end = sorted((t, m) for m, t in when.values() if t < w.end_utc)

    def mastery_evidence(t: datetime, m: ObjectiveMastery) -> list[Evidence]:
        out = [Evidence(type="objective", id=m.objective_id, at=t, detail=objs[m.objective_id][1])]
        for kind, attempt_ids in ((m.evidence or {}).get("attempt_ids") or {}).items():
            out += [Evidence(type="attempt", id=a, detail=f"{kind} evidence") for a in attempt_ids]
        return out

    figures.append(
        figure(
            "mastery",
            "Objectives mastered with verified evidence (by the end of the window)",
            len(by_end),
            len(ids),
            w,
            [e for t, m in by_end for e in mastery_evidence(t, m)],
        )
    )
    before = sum(1 for t, _ in by_end if t < w.start_utc)
    in_window = [(t, m) for t, m in by_end if t >= w.start_utc]
    figures.append(
        figure(
            "mastery_in_window",
            "Objectives newly mastered in the window (of those not mastered before it)",
            len(in_window),
            len(ids) - before,
            w,
            [e for t, m in in_window for e in mastery_evidence(t, m)],
        )
    )

    # ---- scores and misconceptions: attempts made in the window
    attempts = (
        await db.scalars(
            select(Attempt)
            .join(ContentItem, ContentItem.id == Attempt.question_id)
            .where(
                Attempt.student_id == student.id,
                ContentItem.objective_id.in_(ids),
                Attempt.created_at >= w.start_utc,
                Attempt.created_at < w.end_utc,
            )
            .order_by(Attempt.created_at)
        )
    ).all()

    def ev(a: Attempt) -> Evidence:
        tag = f" · {a.misconception_tag}" if a.misconception_tag else ""
        return Evidence(
            type="attempt",
            id=str(a.id),
            at=a.created_at,
            detail=f"{a.question_id} · {a.purpose} · {a.verdict}{tag}",
        )

    graded = [a for a in attempts if a.verdict in GRADED]
    correct = [a for a in graded if a.verdict == "correct"]
    figures.append(
        figure(
            "score",
            "Checked answers that were correct",
            len(correct),
            len(graded),
            w,
            [ev(a) for a in graded],
        )
    )
    for purpose in sorted({a.purpose for a in graded}):
        mine = [a for a in graded if a.purpose == purpose]
        figures.append(
            figure(
                f"score:{purpose}",
                f"Correct {purpose} answers",
                sum(a.verdict == "correct" for a in mine),
                len(mine),
                w,
                [ev(a) for a in mine],
            )
        )
    partial = [a for a in graded if a.verdict == "partial"]
    figures.append(
        figure(
            "partial",
            "Checked answers that were partly right",
            len(partial),
            len(graded),
            w,
            [ev(a) for a in partial],
        )
    )
    unchecked = [a for a in attempts if a.verdict in UNCHECKED]
    figures.append(
        figure(
            "unchecked",
            "Answers saved but not checked (no grader, or waiting for confirmation)",
            len(unchecked),
            len(attempts),
            w,
            [ev(a) for a in unchecked],
        )
    )
    tagged: dict[str, list[Attempt]] = defaultdict(list)
    for a in graded:
        if a.misconception_tag:
            tagged[a.misconception_tag].append(a)
    labels = await misconception_labels(db, ids, list(tagged))
    for tag, mine in sorted(tagged.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        figures.append(
            figure(
                f"misconception:{tag}",
                labels.get(tag, tag),
                len(mine),
                len(graded),
                w,
                [ev(a) for a in mine],
            )
        )

    # ---- consistency: attended / scheduled
    figures.append(await consistency(db, student, objs, subject, w))

    # ---- revision recommendations (ENG-07), due by the end of the window
    items = (
        await db.scalars(
            select(RevisionItem)
            .where(
                RevisionItem.student_id == student.id,
                RevisionItem.objective_id.in_(ids),
                RevisionItem.due_at.is_not(None),
            )
            .order_by(RevisionItem.due_at)
        )
    ).all()
    due = [r for r in items if r.due_at is not None and r.due_at < w.end_utc]
    figures.append(
        figure(
            "revision_due",
            "Mastered objectives due for revision (recommended next)",
            len(due),
            len(items),
            w,
            [
                Evidence(
                    type="objective", id=r.objective_id, at=r.due_at, detail=objs[r.objective_id][1]
                )
                for r in due
            ],
        )
    )
    details = await build_details(db, student, objs, w, subject)
    return Report(
        child_id=student.id,
        grade=student.grade,
        subject=subject,
        window=w,
        generated_at=now,
        figures=figures,
        subjects=details.subjects,
        tests=details.tests,
        highlights=highlights(figures),
        suggested_action=suggested_action(figures),
    )


def highlights(figures: list[Figure]) -> list[str]:
    by_key = {f.key: f for f in figures}
    out: list[str] = []
    new = by_key.get("mastery_in_window")
    if new and new.numerator:
        names = [e.detail for e in new.evidence if e.type == "objective"]
        out.append(f"Newly mastered in this period: {', '.join(names)}.")
    score = by_key.get("score")
    if score and score.denominator:
        out.append(f"{score.numerator} of {score.denominator} checked answers were correct.")
    pending = by_key.get("unchecked")
    if pending and pending.numerator:
        out.append(f"{pending.numerator} answers still need checking or confirmation.")
    return out


def suggested_action(figures: list[Figure]) -> str:
    for f in figures:
        if f.key == "revision_due" and f.numerator:
            return "Open Today for a short review of a previously mastered skill."
    for f in figures:
        if f.key.startswith("misconception:") and f.numerator:
            return f"Practise {f.label.lower()} together. Ask your learner to explain each step."
    return "Open Today for the next activity, then ask your learner to explain one example."


async def misconception_labels(db: AsyncSession, ids: list[str], tags: list[str]) -> dict[str, str]:
    if not tags:
        return {}
    rows = await db.execute(
        select(ContentItem.structure, ContentVariant.body)
        .join(ContentVariant, ContentVariant.item_id == ContentItem.id)
        .where(
            ContentItem.objective_id.in_(ids),
            ContentItem.kind == "misconception",
            ContentVariant.locale == "en-IN",
        )
    )
    out: dict[str, str] = {}
    for structure, body in rows:
        tag = (structure or {}).get("tag")
        if tag in tags and tag not in out and (body or {}).get("title"):
            out[tag] = f"Misconception: {body['title']}"
    return out


async def consistency(
    db: AsyncSession,
    student: Student,
    objs: dict[str, tuple[str, str]],
    subject: str | None,
    w: Window,
) -> Figure:
    tz = ZoneInfo(w.timezone)
    subjects = {s for s, _ in objs.values()} | {s for s in student.subjects if subject in (None, s)}
    slots = (
        await db.scalars(
            select(ScheduleSlot).where(
                ScheduleSlot.student_id == student.id,
                ScheduleSlot.subject.in_(subjects),
                ScheduleSlot.valid_from < w.end_utc,
                or_(ScheduleSlot.valid_to.is_(None), ScheduleSlot.valid_to > w.start_utc),
            )
        )
    ).all()
    # Occurrences: (local date, subject) -> slot evidence, started in the window and before now.
    due: dict[tuple[date, str], list[Evidence]] = defaultdict(list)
    day = w.start
    while day <= w.end:
        for s in slots:
            if s.weekday != day.weekday():
                continue
            at = datetime.combine(day, s.local_start_time, tz).astimezone(UTC)
            if not (w.start_utc <= at < w.end_utc):
                continue
            if not (s.valid_from <= at and (s.valid_to is None or at < s.valid_to)):
                continue
            due[(day, s.subject)].append(
                Evidence(type="slot", id=str(s.id), at=at, detail=f"{s.subject} slot")
            )
        day += timedelta(days=1)
    # Sessions by (local date, subject).
    rows = await db.execute(
        select(LessonSession.id, LessonSession.started_at, Lesson.objective_id)
        .join(Lesson, Lesson.id == LessonSession.lesson_id)
        .where(
            LessonSession.student_id == student.id,
            LessonSession.started_at >= w.start_utc,
            LessonSession.started_at < w.end_utc,
        )
        .order_by(LessonSession.started_at)
    )
    ran: dict[tuple[date, str], list[Evidence]] = defaultdict(list)
    for sid, started, oid in rows:
        if oid in objs:
            ran[(started.astimezone(tz).date(), objs[oid][0])].append(
                Evidence(type="session", id=str(sid), at=started, detail=f"{objs[oid][0]} lesson")
            )
    scheduled = sum(len(v) for v in due.values())
    attended = 0
    evidence: list[Evidence] = []
    for key, occurrences in sorted(due.items()):
        sessions = ran.get(key, [])[: len(occurrences)]  # one session per slot at most
        attended += len(sessions)
        evidence += occurrences + sessions
    return figure(
        "consistency",
        "Scheduled sessions attended (a lesson of that subject on the scheduled day)",
        attended,
        scheduled,
        w,
        evidence,
    )
