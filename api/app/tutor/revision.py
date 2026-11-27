"""ENG-07 spaced revision. Intervals and items per review come from each objective's authored
`revision_config` item (content/, e.g. intervals_days [1, 3, 7, 21], items_per_review 2).

- When an objective is first mastered, the worker job schedules review 0 at
  mastered_at + intervals[0] days.
- A finished revision session moves the schedule: all answers correct -> the next interval;
  any wrong -> back to the first interval; after the last interval -> done (due_at NULL).
- Due items surface on the student's home page at the next visit.
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ContentItem, ObjectiveMastery, RevisionItem


def next_due(
    intervals: list[int], step: int, all_correct: bool, now: datetime
) -> tuple[int, datetime | None]:
    """Pure scheduling rule: (new step, next due time or None when finished)."""
    if not all_correct:
        return 0, now + timedelta(days=intervals[0])
    step += 1
    if step >= len(intervals):
        return step, None
    return step, now + timedelta(days=intervals[step])


async def config(db: AsyncSession, objective_id: str) -> dict[str, Any] | None:
    structure = await db.scalar(
        select(ContentItem.structure).where(
            ContentItem.objective_id == objective_id, ContentItem.kind == "revision_config"
        )
    )
    return dict(structure) if structure else None


def mastered_at(m: ObjectiveMastery) -> datetime:
    raw = (m.evidence or {}).get("mastered_at")
    return datetime.fromisoformat(raw) if raw else m.updated_at


async def schedule_new(db: AsyncSession, now: datetime | None = None) -> int:
    """Worker job body: schedule review 0 for every mastered objective without a schedule.
    Idempotent (ON CONFLICT DO NOTHING); returns how many schedules it created."""
    del now  # due dates are anchored on the mastery time, not on when the job runs
    rows = await db.execute(
        select(ObjectiveMastery)
        .outerjoin(
            RevisionItem,
            (RevisionItem.student_id == ObjectiveMastery.student_id)
            & (RevisionItem.objective_id == ObjectiveMastery.objective_id),
        )
        .where(ObjectiveMastery.mastered, RevisionItem.student_id.is_(None))
    )
    created = 0
    for (m,) in rows:
        cfg = await config(db, m.objective_id)
        if not cfg:
            continue
        due = mastered_at(m) + timedelta(days=int(cfg["intervals_days"][0]))
        res = await db.execute(
            insert(RevisionItem)
            .values(student_id=m.student_id, objective_id=m.objective_id, step=0, due_at=due)
            .on_conflict_do_nothing()
            .returning(RevisionItem.student_id)
        )
        created += res.first() is not None
    await db.commit()
    return created


async def due(db: AsyncSession, student_id: uuid.UUID, now: datetime) -> list[RevisionItem]:
    rows = await db.scalars(
        select(RevisionItem)
        .where(RevisionItem.student_id == student_id, RevisionItem.due_at <= now)
        .order_by(RevisionItem.due_at)
    )
    return list(rows)


async def record_review(
    db: AsyncSession, student_id: uuid.UUID, objective_id: str, all_correct: bool, now: datetime
) -> None:
    item = await db.get(RevisionItem, (student_id, objective_id))
    cfg = await config(db, objective_id)
    if item is None or cfg is None:
        return
    item.step, item.due_at = next_due(list(cfg["intervals_days"]), item.step, all_correct, now)
    item.last_reviewed_at = item.updated_at = now


def pick_items(practice: list[str], step: int, per_review: int) -> list[str]:
    """Rotate through the objective's practice items so each review differs."""
    if not practice:
        return []
    start = (step * per_review) % len(practice)
    return [practice[(start + i) % len(practice)] for i in range(min(per_review, len(practice)))]


def utcnow() -> datetime:
    return datetime.now(UTC)
