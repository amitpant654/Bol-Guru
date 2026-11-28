"""ENG-04 mastery and CUR-05 completion, computed only from persisted evidence.

Mastery needs, per the objective's own thresholds (`objectives.mastery`):
- `min_correct_practice` different practice questions answered correctly and independently
  (no hints, not a recheck after remediation: attempts.independent),
- if `require_reasoning`: a reasoning answer the rubric grader (ENG-03 tier 2) judged correct.
  Without a grader it is "not_checked", never assumed,
- if `require_transfer_without_hints`: a correct transfer answer with no hints.

Completion (blocks covered) is reported separately and never implies mastery (CUR-05).
Phase 3 never revokes mastery; spaced revision (app/tutor/revision.py) keeps it fresh.
"""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Attempt,
    BlockView,
    ContentItem,
    Lesson,
    LessonSession,
    Objective,
    ObjectiveCompletion,
    ObjectiveMastery,
)

RULE_VERSION = 1
BLOCK_KINDS = ("explanation_step", "worked_example", "misconception")
Criterion = Literal["met", "not_met", "not_checked", "not_required"]


@dataclass
class Report:
    objective_id: str
    mastered: bool
    practice_correct: int
    practice_needed: int
    reasoning: Criterion
    transfer: Criterion
    evidence: dict[str, list[str]] = field(default_factory=dict)


@dataclass(frozen=True)
class Evidence:
    """The fields of one attempt the rule looks at."""

    id: str
    question_id: str
    purpose: str
    verdict: str
    grader: str
    hints_used: int
    independent: bool


def rule(objective_id: str, cfg: dict[str, Any], attempts: list[Evidence]) -> Report:
    """Pure ENG-04 rule (unit-tested on its own)."""
    need = int(cfg.get("min_correct_practice", 1))
    practice: dict[str, str] = {}
    for a in attempts:
        if a.purpose == "practice" and a.independent and a.verdict == "correct":
            practice.setdefault(a.question_id, a.id)  # a question counts once
    reasoning_ok = [
        a.id
        for a in attempts
        if a.purpose == "reasoning" and a.grader == "rubric_model" and a.verdict == "correct"
    ]
    reasoning_bad = [
        a.id
        for a in attempts
        if a.purpose == "reasoning" and a.grader == "rubric_model" and a.verdict == "incorrect"
    ]
    transfer_ok = [
        a.id
        for a in attempts
        if a.purpose == "transfer" and a.verdict == "correct" and a.hints_used == 0
    ]
    reasoning: Criterion = "not_required"
    if cfg.get("require_reasoning", True):
        reasoning = "met" if reasoning_ok else "not_met" if reasoning_bad else "not_checked"
    transfer: Criterion = "not_required"
    if cfg.get("require_transfer_without_hints", True):
        transfer = "met" if transfer_ok else "not_met"
    mastered = (
        len(practice) >= need
        and reasoning in ("met", "not_required")
        and transfer in ("met", "not_required")
    )
    return Report(
        objective_id,
        mastered,
        len(practice),
        need,
        reasoning,
        transfer,
        {
            "practice": list(practice.values()),
            "reasoning": reasoning_ok[:1],
            "transfer": transfer_ok[:1],
        },
    )


async def evaluate(
    db: AsyncSession, student_id: uuid.UUID, objective_id: str, record: bool = True
) -> Report:
    """Evaluate and (when `record`) store mastery with its evidence the first time it is met."""
    cfg = await db.scalar(select(Objective.mastery).where(Objective.id == objective_id)) or {}
    rows = await db.scalars(
        select(Attempt)
        .join(ContentItem, ContentItem.id == Attempt.question_id)
        .where(Attempt.student_id == student_id, ContentItem.objective_id == objective_id)
        .order_by(Attempt.created_at)
    )
    report = rule(
        objective_id,
        cfg,
        [
            Evidence(
                str(a.id),
                a.question_id,
                a.purpose,
                a.verdict,
                a.grader,
                a.hints_used,
                a.independent,
            )
            for a in rows
        ],
    )
    if report.mastered and record:
        existing = await db.get(ObjectiveMastery, (student_id, objective_id))
        if existing is None or not existing.mastered:
            evidence = {
                "rule_version": RULE_VERSION,
                "thresholds": cfg,
                "attempt_ids": report.evidence,
                "mastered_at": datetime.now(UTC).isoformat(),
            }
            await db.execute(
                insert(ObjectiveMastery)
                .values(
                    student_id=student_id,
                    objective_id=objective_id,
                    mastered=True,
                    evidence=evidence,
                    updated_at=func.now(),
                )
                .on_conflict_do_update(
                    index_elements=["student_id", "objective_id"],
                    set_={"mastered": True, "evidence": evidence, "updated_at": func.now()},
                )
            )
    return report


async def mastered(db: AsyncSession, student_id: uuid.UUID, objective_id: str) -> bool:
    row = await db.get(ObjectiveMastery, (student_id, objective_id))
    return bool(row and row.mastered)


async def independent_correct(db: AsyncSession, student_id: uuid.UUID, objective_id: str) -> int:
    n = await db.scalar(
        select(func.count(func.distinct(Attempt.question_id)))
        .join(ContentItem, ContentItem.id == Attempt.question_id)
        .where(
            Attempt.student_id == student_id,
            ContentItem.objective_id == objective_id,
            Attempt.purpose == "practice",
            Attempt.independent,
            Attempt.verdict == "correct",
        )
    )
    return int(n or 0)


async def update_completion(db: AsyncSession, student_id: uuid.UUID, lesson_id: str) -> None:
    """CUR-05: distinct authored blocks shown across all of this student's sessions of the
    lesson, out of the objective's blocks. Content covered, not learning."""
    objective_id = await db.scalar(select(Lesson.objective_id).where(Lesson.id == lesson_id))
    if objective_id is None:
        return
    blocks = set(
        await db.scalars(
            select(ContentItem.id).where(
                ContentItem.objective_id == objective_id, ContentItem.kind.in_(BLOCK_KINDS)
            )
        )
    )
    shown: set[str] = set()
    for state in await db.scalars(
        select(LessonSession.state).where(
            LessonSession.student_id == student_id, LessonSession.lesson_id == lesson_id
        )
    ):
        shown.update(b for b in state.get("shown_blocks", []) if b in blocks)
    if shown:  # ADR-0010: when each block was first shown, for windowed completion
        await db.execute(
            insert(BlockView)
            .values(
                [
                    {"student_id": student_id, "block_id": b, "objective_id": objective_id}
                    for b in shown
                ]
            )
            .on_conflict_do_nothing()
        )
    await db.execute(
        insert(ObjectiveCompletion)
        .values(
            student_id=student_id,
            objective_id=objective_id,
            blocks_completed=len(shown),
            blocks_total=len(blocks),
            updated_at=func.now(),
        )
        .on_conflict_do_update(
            index_elements=["student_id", "objective_id"],
            set_={
                "blocks_completed": len(shown),
                "blocks_total": len(blocks),
                "updated_at": func.now(),
            },
        )
    )
