"""Subject and test reporting from saved curriculum, checkpoints and answer records."""

from collections import defaultdict
from datetime import datetime
from typing import TYPE_CHECKING

from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Attempt,
    BlockView,
    Chapter,
    ContentItem,
    Lesson,
    LessonSession,
    Objective,
    ObjectiveMastery,
    Student,
    Topic,
)
from app.tutor.mastery import BLOCK_KINDS
from app.tutor.revision import mastered_at

if TYPE_CHECKING:
    from app.report import Window


class Counts(BaseModel):
    correct: int = 0
    incorrect: int = 0
    partial: int = 0
    unchecked: int = 0

    @property
    def checked(self) -> int:
        return self.correct + self.incorrect + self.partial


class TopicResult(BaseModel):
    objective_id: str
    title: str
    answers: Counts


class TestScore(BaseModel):
    id: str
    subject: str
    title: str
    at: datetime
    total: int
    answered: int
    correct: int
    unchecked: int
    completed: bool
    percent: int | None
    topics: list[TopicResult]


class SubjectProgress(BaseModel):
    subject: str
    sections_covered: int
    sections_total: int
    skills_mastered: int
    skills_total: int
    answers: Counts
    tests_completed: int
    summary: str


class ReportDetails(BaseModel):
    subjects: list[SubjectProgress] = Field(default_factory=list)
    tests: list[TestScore] = Field(default_factory=list)


def count_answers(verdicts: list[str]) -> Counts:
    return Counts(
        correct=verdicts.count("correct"),
        incorrect=verdicts.count("incorrect"),
        partial=verdicts.count("partial"),
        unchecked=sum(v not in ("correct", "incorrect", "partial") for v in verdicts),
    )


async def build_details(
    db: AsyncSession,
    student: Student,
    objs: dict[str, tuple[str, str]],
    w: Window,
    selected_subject: str | None = None,
) -> ReportDetails:
    ids = list(objs)
    items = dict(
        (await db.execute(
            select(ContentItem.id, ContentItem.objective_id).where(
                ContentItem.objective_id.in_(ids),
                ContentItem.kind.in_(BLOCK_KINDS),
            )
        )).all()
    )
    covered = list(
        await db.scalars(
            select(BlockView).where(
                BlockView.student_id == student.id,
                BlockView.block_id.in_(items),
                BlockView.first_shown_at < w.end_utc,
            )
        )
    )
    mastered = [
        m
        for m in await db.scalars(
            select(ObjectiveMastery).where(
                ObjectiveMastery.student_id == student.id,
                ObjectiveMastery.objective_id.in_(ids),
                ObjectiveMastery.mastered,
            )
        )
        if mastered_at(m) < w.end_utc
    ]
    # All earlier test attempts are needed to recognise a test resumed inside this period.
    rows = list(
        await db.execute(
            select(Attempt, ContentItem.objective_id)
            .join(
                ContentItem,
                ContentItem.id == Attempt.question_id,
            )
            .where(
                Attempt.student_id == student.id,
                ContentItem.objective_id.in_(ids),
                Attempt.created_at < w.end_utc,
                or_(Attempt.purpose == "assessment", Attempt.created_at >= w.start_utc),
            )
            .order_by(Attempt.created_at, Attempt.id)
        )
    )
    by_key: dict[tuple[str, str], list[Attempt]] = defaultdict(list)
    question_objective = {}
    for attempt, oid in rows:
        question_objective[attempt.question_id] = oid
        if attempt.purpose == "assessment":
            by_key[(attempt.question_id, attempt.attempt_key)].append(attempt)
    sessions = list(
        await db.execute(
            select(LessonSession, Chapter.title, Topic.titles)
            .join(
                Lesson,
                Lesson.id == LessonSession.lesson_id,
            )
            .join(Objective, Objective.id == Lesson.objective_id)
            .join(
                Topic,
                Topic.id == Objective.topic_id,
            )
            .join(Chapter, Chapter.id == Topic.chapter_id)
            .where(
                LessonSession.student_id == student.id,
                Lesson.objective_id.in_(ids),
                LessonSession.started_at < w.end_utc,
            )
            .order_by(LessonSession.started_at, LessonSession.id)
        )
    )
    tests: dict[str, TestScore] = {}
    for session, chapter_title, topic_titles in sessions:
        state = session.state or {}
        if state.get("mode") != "ASSESSMENT":
            continue
        results = []
        for result in state.get("test_results", []):
            candidates = by_key.get((result["question_id"], result["attempt_key"]), [])
            matched_attempt = next((a for a in candidates if a.session_id == session.id), None)
            matched_attempt = matched_attempt or (candidates[0] if candidates else None)
            if matched_attempt is not None:
                results.append((matched_attempt, question_objective[matched_attempt.question_id]))
        if not results:
            continue
        # A resumed checkpoint repeats earlier results. Use the first answer's identity
        # so it remains one test, with the fullest snapshot available at the window end.
        key = str(results[0][0].id)
        at = max(a.created_at for a, _ in results)
        if at < w.start_utc:
            continue
        total = len(state.get("plan", {}).get("test", []))
        if not total:
            continue
        verdicts = count_answers([a.verdict for a, _ in results])
        completed = len(results) == total
        per_topic: dict[str, list[str]] = defaultdict(list)
        for attempt, oid in results:
            per_topic[oid].append(attempt.verdict)
        subject = objs[results[0][1]][0]
        score = TestScore(
            id=key,
            subject=subject,
            title=chapter_title or topic_titles.get("en-IN") or "Chapter test",
            at=at,
            total=total,
            answered=len(results),
            correct=verdicts.correct,
            unchecked=verdicts.unchecked,
            completed=completed,
            percent=round(100 * verdicts.correct / total)
            if completed and not verdicts.unchecked
            else None,
            topics=[
                TopicResult(objective_id=oid, title=objs[oid][1], answers=count_answers(values))
                for oid, values in per_topic.items()
            ],
        )
        if key not in tests or tests[key].answered <= score.answered:
            tests[key] = score
    ordered = sorted(tests.values(), key=lambda test: (test.at, test.id))
    subjects = []
    for subject in student.subjects:
        subject_ids = {oid for oid, (subj, _) in objs.items() if subj == subject}
        if selected_subject is not None and subject != selected_subject:
            continue
        answers = count_answers(
            [
                a.verdict
                for a, oid in rows
                if oid in subject_ids and a.created_at >= w.start_utc and a.purpose != "assessment"
            ]
        )
        n_mastered = sum(m.objective_id in subject_ids for m in mastered)
        completed_count = sum(t.subject == subject and t.completed for t in ordered)
        summary = (
            f"{answers.correct} of {answers.checked} checked lesson answers were correct "
            f"during this period. {n_mastered} of {len(subject_ids)} skills mastered overall."
            if answers.checked
            else f"No checked lesson answers in this period. "
            f"{n_mastered} of {len(subject_ids)} skills mastered overall."
        )
        if not subject_ids:
            summary = "No lesson content is available for this subject and grade yet."
        subjects.append(
            SubjectProgress(
                subject=subject,
                sections_covered=sum(v.objective_id in subject_ids for v in covered),
                sections_total=sum(oid in subject_ids for oid in items.values()),
                skills_mastered=n_mastered,
                skills_total=len(subject_ids),
                answers=answers,
                tests_completed=completed_count,
                summary=summary,
            )
        )
    return ReportDetails(subjects=subjects, tests=ordered)
