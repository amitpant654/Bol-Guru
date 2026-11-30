"""Lesson sessions: the only place that runs the engine against the database.

- Grades and attempts are written here only (ENG-05: idempotent on (session_id, attempt_key)).
- The engine state is the checkpoint; `_save` writes it with optimistic concurrency on
  `state_version`. A stale writer gets `Conflict` and nothing is written.
- Text mode (routes) and voice tools (app/tutor/tools.py) both call these functions, so they
  run the same engine on the same authored content (UX-03).
"""

import json
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel
from redis.asyncio import Redis
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, settings
from app.content.serve import DRAFT_BADGE, allowed_statuses
from app.grading.grade import Grade, grade_candidate, grade_text
from app.grading.numbers import Lexicon, yes_no
from app.grading.rubric import grade_reasoning, grade_with_rubric
from app.models import (
    Attempt,
    Chapter,
    ContentItem,
    ContentVariant,
    DoubtGap,
    LanguagePack,
    Lesson,
    LessonSession,
    Objective,
    ObjectiveCompletion,
    ObjectivePrerequisite,
    RevisionItem,
    Student,
    Textbook,
    Topic,
)
from app.tutor import journey, mastery, retrieval, revision
from app.tutor.engine import (
    ConfirmNo,
    Doubt,
    Effect,
    Event,
    Graded,
    Hint,
    Plan,
    Repeat,
    SetLocale,
    Start,
    State,
    Stop,
    resume_from,
    transition,
)
from app.tutor.visuals import FractionVisual, fraction_visual

TEST_SIZE = 5
MAX_ANSWER_CHARS = 500  # SAFE-04 input length limit (also enforced by the request models)


class Conflict(Exception):
    """The checkpoint changed underneath this writer (stale state_version)."""


class NotFound(Exception):
    pass


# ---------------------------------------------------------------- content access


@dataclass(frozen=True)
class Item:
    id: str
    kind: str
    objective_id: str
    version: int
    structure: dict[str, Any]
    body: dict[str, Any]
    is_draft: bool


async def load_items(db: AsyncSession, ids: list[str], locale: str) -> dict[str, Item]:
    rows = await db.execute(
        select(ContentItem, ContentVariant)
        .join(ContentVariant, ContentVariant.item_id == ContentItem.id)
        .where(
            ContentItem.id.in_(ids),
            ContentVariant.locale == locale,
            ContentVariant.review_status.in_(allowed_statuses()),
        )
    )
    return {
        i.id: Item(
            i.id,
            i.kind,
            i.objective_id,
            i.version,
            i.structure,
            v.body,
            v.review_status != "approved",
        )
        for i, v in rows
    }


async def packs(db: AsyncSession) -> dict[str, dict[str, Any]]:
    rows = await db.scalars(select(LanguagePack))
    return {p.code: p.data for p in rows}


def ui_text(all_packs: dict[str, dict[str, Any]], locale: str, key: str, **params: str) -> str:
    text = str(all_packs.get(locale, {}).get("ui_strings", {}).get(key, key))
    for k, v in params.items():
        text = text.replace("{" + k + "}", v)
    return text


async def visible_objective(db: AsyncSession, student: Student, objective_id: str) -> bool:
    """A student sees only objectives of their grade and subjects."""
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
    return row.first() is not None


async def build_plan(
    db: AsyncSession, objective_id: str, locale: str, student_id: uuid.UUID | None = None
) -> Plan:
    served = (
        select(ContentItem.id)
        .join(ContentVariant, ContentVariant.item_id == ContentItem.id)
        .where(
            ContentVariant.locale == locale, ContentVariant.review_status.in_(allowed_statuses())
        )
    )
    rows = (
        await db.execute(
            select(ContentItem)
            .where(ContentItem.objective_id == objective_id, ContentItem.id.in_(served))
            .order_by(ContentItem.position)
        )
    ).scalars()
    plan = Plan()
    by_kind = {
        "diagnostic_question": plan.diagnostic,
        "explanation_step": plan.steps,
        "worked_example": plan.examples,
        "practice_question": plan.practice,
        "transfer_question": plan.transfer,
    }
    ids = []
    for item in rows:
        ids.append(item.id)
        if item.kind in by_kind:
            by_kind[item.kind].append(item.id)
        elif item.kind == "misconception":
            plan.misconceptions[str(item.structure["tag"])] = item.id
    for item_id, it in (
        await load_items(db, [*plan.diagnostic, *plan.practice, *plan.transfer], locale)
    ).items():
        plan.hints[item_id] = len(it.body.get("hints", [])) or len(plan.steps)
    # UX-01: steps the viewer can highlight. A worked example has one per authored step.
    for item_id, it in (await load_items(db, plan.examples, locale)).items():
        plan.steps_count[item_id] = max(1, len(it.body.get("steps", [])))
    thresholds = await db.scalar(select(Objective.mastery).where(Objective.id == objective_id))
    plan.min_correct = int((thresholds or {}).get("min_correct_practice", 1))
    # Cover objectives evenly, preferring questions this learner has seen least often.
    chapter_id = await db.scalar(
        select(Topic.chapter_id)
        .join(Objective, Objective.topic_id == Topic.id)
        .where(Objective.id == objective_id)
    )
    questions = (
        await db.execute(
            select(ContentItem.objective_id, ContentItem.id)
            .join(Objective, Objective.id == ContentItem.objective_id)
            .join(Topic, Topic.id == Objective.topic_id)
            .where(
                Topic.chapter_id == chapter_id,
                ContentItem.kind == "assessment_question",
                ContentItem.id.in_(served),
            )
            .order_by(Topic.position, Objective.position, ContentItem.position)
        )
    ).all()
    counts = (
        {
            row[0]: row[1]
            for row in (
                await db.execute(
                    select(Attempt.question_id, func.count())
                    .where(
                        Attempt.student_id == student_id,
                        Attempt.purpose == "assessment",
                        Attempt.question_id.in_([qid for _, qid in questions]),
                    )
                    .group_by(Attempt.question_id)
                )
            ).all()
        }
        if student_id
        else {}
    )
    groups: dict[str, list[str]] = {}
    for oid, qid in questions:
        groups.setdefault(oid, []).append(qid)
    for group in groups.values():
        group.sort(key=lambda qid: counts.get(qid, 0))
    for index in range(max((len(group) for group in groups.values()), default=0)):
        for group in groups.values():
            if index < len(group):
                plan.test.append(group[index])
    plan.test = plan.test[: max(TEST_SIZE, len(groups))]
    return plan


# ---------------------------------------------------------------- view


class Message(BaseModel):
    kind: Literal["say", "block", "question", "hint", "summary", "route"]
    text: str | None = None
    item_kind: str | None = None
    block_id: str | None = None
    question_id: str | None = None
    body: dict[str, Any] | None = None
    is_draft: bool = False
    needs_grader: bool = False  # a rubric-only question (ADR-0008): unchecked without a key


class TestProgress(BaseModel):
    index: int
    total: int


class View(BaseModel):
    session_id: uuid.UUID
    lesson_id: str
    mode: str
    locale: str
    status: str
    phase: str
    tutor_mode: str
    awaiting: str | None
    question_id: str | None
    block_id: str | None
    content_step: int = 0  # UX-01: highlighted step within block_id
    kind: str = "lesson"
    route_lesson: str | None = None  # gap routing: the prerequisite lesson to do first
    return_lesson: str | None = None  # after a routed lesson: where to go back to
    seq: int
    state_version: int
    draft_badge: str
    explanation_style: Literal["default", "hinglish"] = "default"
    grader_available: bool = False  # ENG-03 tier 2 (OPENAI_API_KEY set)
    test: TestProgress | None
    messages: list[Message]


def _question_body(item: Item, locale: str = "en-IN", *, teaching: bool = False) -> dict[str, Any]:
    # Never the answer key: only what the child is shown.
    body = {k: v for k, v in item.body.items() if k in ("prompt", "options")}
    if teaching and item.objective_id.startswith("math."):
        if visual := fraction_visual(str(body.get("prompt", "")), locale):
            body["fraction_visual"] = visual
    return body


async def authored_hints(db: AsyncSession, state: State, question_id: str) -> list[Message]:
    """Prefer question-specific hints, then the served objective explanation steps."""
    question = (await load_items(db, [question_id], state.locale)).get(question_id)
    if question is None:
        return []
    hints = question.body.get("hints", [])
    if hints:
        return [
            Message(
                kind="hint", question_id=question_id, text=str(text), is_draft=question.is_draft
            )
            for text in hints
        ]
    steps = await load_items(db, state.plan.steps, state.locale)
    return [
        Message(
            kind="hint",
            question_id=question_id,
            text=str(steps[key].body["text"]),
            is_draft=steps[key].is_draft,
        )
        for key in state.plan.steps
        if key in steps and steps[key].body.get("text")
    ]


async def next_lesson(db: AsyncSession, sess: LessonSession) -> dict[str, Any] | None:
    student = await db.get(Student, sess.student_id)
    assert student is not None
    skills = (await journey.build(db, student)).skills
    current = next((skill for skill in skills if skill.lesson_id == sess.lesson_id), None)
    if current is None:
        return None
    following = False
    mastered = {skill.objective_id for skill in skills if skill.state == "mastered"}
    for skill in skills:
        if skill.lesson_id == sess.lesson_id:
            following = True
            continue
        if not following or skill.subject != current.subject or not skill.available:
            continue
        if skill.state == "mastered":
            continue
        prerequisites = set(
            await db.scalars(
                select(ObjectivePrerequisite.prerequisite_id).where(
                    ObjectivePrerequisite.objective_id == skill.objective_id
                )
            )
        )
        if prerequisites <= mastered | {current.objective_id}:
            return {"lesson_id": skill.lesson_id, "titles": skill.titles}
    return None


async def summary(db: AsyncSession, sess: LessonSession) -> dict[str, Any]:
    """A verified summary: only figures computed from persisted attempts and the checkpoint."""
    state = State.model_validate(sess.state)
    rows = list(
        await db.scalars(
            select(Attempt)
            .where(Attempt.session_id == sess.id)
            .order_by(Attempt.created_at, Attempt.id)
        )
    )
    graded = [a for a in rows if a.verdict in ("correct", "incorrect", "partial")]
    tags = sorted({a.misconception_tag for a in rows if a.misconception_tag})
    out: dict[str, Any] = {
        "answers_pending": sum(a.verdict in ("ungraded", "needs_confirmation") for a in rows),
        "answers_graded": len(graded),
        "answers_correct": sum(a.verdict == "correct" for a in graded),
        "misconceptions": tags,
        "evidence_attempt_ids": [str(a.id) for a in rows],
    }
    if state.test_results and state.kind == "revision":
        out["revision"] = {
            "correct": sum(r.verdict == "correct" for r in state.test_results),
            "total": len(state.plan.revision),
        }
    elif state.test_results:
        out["test"] = {
            "correct": sum(r.verdict == "correct" for r in state.test_results),
            "answered": len(state.test_results),
            "total": len(state.plan.test),
        }
    objective_id = await db.scalar(select(Lesson.objective_id).where(Lesson.id == sess.lesson_id))
    if objective_id:
        out["titles"] = await db.scalar(
            select(Objective.titles).where(Objective.id == objective_id)
        )
    out["next_action"] = "resume" if state.resume_phase else "today"
    if objective_id and state.kind == "lesson":
        report = await mastery.evaluate(db, sess.student_id, objective_id)
        comp = await db.get(ObjectiveCompletion, (sess.student_id, objective_id))
        out["mastery"] = {
            "mastered": report.mastered,
            "practice": {"correct": report.practice_correct, "needed": report.practice_needed},
            "reasoning": report.reasoning,
            "transfer": report.transfer,
        }
        out["completion"] = (
            {"done": comp.blocks_completed, "total": comp.blocks_total} if comp else None
        )
    transfers = [a for a in rows if a.purpose == "transfer"]
    completed = state.phase in ("SUMMARY", "ENDED") and state.resume_phase in (None, "SUMMARY")
    successful = (
        completed
        and state.kind == "lesson"
        and bool(transfers)
        and transfers[-1].verdict == "correct"
    )
    out["next_lesson"] = await next_lesson(db, sess) if successful else None
    return out


async def render(db: AsyncSession, sess: LessonSession, effects: list[Effect]) -> list[Message]:
    state = State.model_validate(sess.state)
    ids = [str(e[k]) for e in effects for k in ("block_id", "question_id") if e.get(k)]
    items = await load_items(db, ids, state.locale)
    all_packs = await packs(db)
    out: list[Message] = []
    for e in effects:
        t = e["type"]
        if t == "say":
            text = ui_text(all_packs, state.locale, e["key"], **e.get("params", {}))
            out.append(Message(kind="say", text=text))
        elif t in ("show", "ask", "hint") and (
            item := items.get(e.get("block_id") or e.get("question_id", ""))
        ):
            if t == "show":
                out.append(
                    Message(
                        kind="block",
                        item_kind=item.kind,
                        block_id=item.id,
                        body={
                            **item.body,
                            "fraction_visual": _block(item, state.locale).fraction_visual,
                        }
                        if state.mode != "ASSESSMENT"
                        else item.body,
                        is_draft=item.is_draft,
                    )
                )
            elif t == "ask":
                out.append(
                    Message(
                        kind="question",
                        item_kind=item.kind,
                        question_id=item.id,
                        body=_question_body(
                            item, state.locale, teaching=state.mode != "ASSESSMENT"
                        ),
                        is_draft=item.is_draft,
                        needs_grader=item.structure.get("answer", {}).get("type") == "text",
                    )
                )
            else:
                hints = await authored_hints(db, state, item.id)
                level = int(e["level"])
                if 0 < level <= len(hints):
                    out.append(hints[level - 1])
        elif t == "feedback":
            fb = (await load_items(db, [e["question_id"]], state.locale)).get(e["question_id"])
            line = (fb.body.get("feedback") or {}).get(e["tag"]) if fb else None
            out.append(
                Message(kind="say", text=line or ui_text(all_packs, state.locale, "incorrect"))
            )
        elif t == "summary":
            out.append(Message(kind="summary", body=await summary(db, sess)))
        elif t == "route":
            titles = (
                await db.scalar(select(Objective.titles).where(Objective.id == e["objective_id"]))
                or {}
            )
            out.append(
                Message(
                    kind="route",
                    body={
                        "lesson_id": f"{e['objective_id']}.lesson",
                        "title": titles.get(state.locale) or titles.get("en-IN"),
                    },
                )
            )
    return out


class Block(BaseModel):
    """One authored block for the on-screen viewer (UX-01). Never an answer key."""

    block_id: str
    kind: str
    title: str | None = None
    text: str | None = None
    steps: list[str] = []
    caption: str | None = None
    illustration_url: str | None = None
    illustration_alt: str | None = None
    fraction_visual: FractionVisual | None = None
    is_draft: bool = False


def _block(item: Item, locale: str = "en-IN") -> Block:
    b = item.body
    ill = item.structure.get("illustration")
    text = b.get("text") or b.get("remediation") or b.get("problem") or b.get("prompt")
    steps = [str(x) for x in b.get("steps", [])]
    if item.kind == "worked_example" and b.get("answer"):
        steps.append(f"= {b['answer']}")
    return Block(
        block_id=item.id,
        kind=item.kind,
        title=b.get("title"),
        text=None if text is None else str(text),
        steps=steps,
        caption=b.get("caption"),
        illustration_url=f"/api/student/illustrations/{ill['file']}" if ill else None,
        illustration_alt=b.get("illustration_alt") if ill else None,
        fraction_visual=fraction_visual(str(text or ""), locale)
        if item.objective_id.startswith("math.") and not ill
        else None,
        is_draft=item.is_draft,
    )


async def material(db: AsyncSession, sess: LessonSession) -> list[Block]:
    """The manifest of every block this session can show, in its locale (ENG-08: the client
    drops events for blocks it doesn't know)."""
    state = State.model_validate(sess.state)
    p = state.plan
    ids = [
        *p.diagnostic,
        *p.steps,
        *p.examples,
        *p.misconceptions.values(),
        *p.practice,
        *p.transfer,
        *p.test,
        *p.revision,
    ]
    items = await load_items(db, ids, state.locale)
    return [_block(items[i], state.locale) for i in dict.fromkeys(ids) if i in items]


def view(sess: LessonSession, messages: list[Message]) -> View:
    state = State.model_validate(sess.state)
    test = (
        TestProgress(index=state.test_index, total=len(state.plan.test))
        if state.mode == "ASSESSMENT"
        else None
    )
    return View(
        session_id=sess.id,
        lesson_id=sess.lesson_id,
        mode=sess.mode,
        locale=state.locale,
        explanation_style=state.explanation_style,
        status=sess.status,
        phase=state.phase,
        tutor_mode=state.mode,
        awaiting=state.awaiting,
        question_id=state.question_id,
        block_id=state.block_id,
        content_step=state.content_step,
        kind=state.kind,
        route_lesson=f"{state.route_to}.lesson" if state.route_to else None,
        return_lesson=state.return_lesson,
        seq=state.seq,
        state_version=sess.state_version,
        draft_badge=DRAFT_BADGE,
        grader_available=bool(settings.openai_key),
        test=test,
        messages=messages,
    )


async def publish(redis: Redis, v: View) -> None:
    """VOICE-07 / ENG-08: one envelope per transition on the session's UI channel."""
    envelope = {
        "session_id": str(v.session_id),
        "lesson_id": v.lesson_id,
        "block_id": v.block_id,
        "question_id": v.question_id,
        "seq": v.seq,
        "state_version": v.state_version,
        "type": "step",
        "payload": v.model_dump(mode="json"),
    }
    await redis.publish(f"lesson:{v.session_id}:events", json.dumps(envelope, ensure_ascii=False))


# ---------------------------------------------------------------- sessions


def _status(state: State) -> str:
    return {"PAUSED": "paused", "ENDED": "ended"}.get(state.phase, "active")


async def _save(db: AsyncSession, sess: LessonSession, state: State) -> None:
    """Optimistic write of the checkpoint. Raises Conflict if someone wrote first.

    In the same transaction it updates completion (CUR-05) and, when a revision session
    reaches its summary, the spaced-revision schedule (ENG-07)."""
    before = State.model_validate(sess.state)
    status = _status(state)
    res = await db.execute(
        update(LessonSession)
        .where(LessonSession.id == sess.id, LessonSession.state_version == sess.state_version)
        .values(
            state=state.model_dump(mode="json"),
            state_version=LessonSession.state_version + 1,
            status=status,
            ended_at=datetime.now(UTC) if status == "ended" else None,
        )
        .returning(LessonSession.state_version)
    )
    if res.scalar_one_or_none() is None:
        raise Conflict
    await db.refresh(sess)
    if state.shown_blocks != before.shown_blocks:
        await mastery.update_completion(db, sess.student_id, sess.lesson_id)
    if state.kind == "revision" and state.phase == "SUMMARY" and before.phase != "SUMMARY":
        all_correct = all(r.verdict == "correct" for r in state.test_results)
        objective_id = await db.scalar(
            select(Lesson.objective_id).where(Lesson.id == sess.lesson_id)
        )
        if objective_id:
            await revision.record_review(
                db, sess.student_id, objective_id, all_correct, revision.utcnow()
            )


async def lesson_for(db: AsyncSession, student: Student, lesson_id: str) -> Lesson:
    lesson = await db.get(Lesson, lesson_id)
    if lesson is None or not await visible_objective(db, student, lesson.objective_id):
        raise NotFound
    return lesson


async def resumable(db: AsyncSession, student: Student, lesson_id: str) -> LessonSession | None:
    """The latest session of this lesson, if it stopped or paused before the end (ENG-06)."""
    latest = await db.scalar(
        select(LessonSession)
        .where(
            LessonSession.student_id == student.id, LessonSession.lesson_id == lesson_id,
            LessonSession.state["explanation_only"].as_boolean().is_not(True),
        )
        .order_by(LessonSession.started_at.desc())
        .limit(1)
    )
    if latest is None:
        return None
    state = State.model_validate(latest.state)
    return (
        latest
        if state.resume_phase is not None
        or (latest.status == "active" and state.phase != "SUMMARY")
        else None
    )


async def start(
    db: AsyncSession,
    redis: Redis,
    student: Student,
    lesson_id: str,
    locale: str,
    mode: Literal["text", "voice"],
    resume: bool,
    kind: Literal["lesson", "revision"] = "lesson",
    return_to: str | None = None,
    explanation_only: bool = False,
) -> View:
    lesson = await lesson_for(db, student, lesson_id)
    if return_to is not None:
        await lesson_for(db, student, return_to)  # only a lesson this student may see
    # One running session per student: stop (and checkpoint) any other active one, so a
    # reloaded tab can resume it.
    for other in list(
        await db.scalars(
            select(LessonSession).where(
                LessonSession.student_id == student.id, LessonSession.status == "active"
            )
        )
    ):
        st, _ = transition(State.model_validate(other.state), Stop(reason="timeout"))
        await _save(db, other, st)
    previous = await resumable(db, student, lesson_id) if resume and kind == "lesson" else None
    if previous is not None:
        restored = resume_from(State.model_validate(previous.state))
        restored.locale = locale
        restored.explanation_style = "default"
        state, effects = transition(restored, Repeat())
        effects.insert(0, {"type": "say", "key": "resumed", "params": {}})
    else:
        plan = await build_plan(db, lesson.objective_id, locale, student.id)
        if explanation_only and not (plan.steps or plan.examples):
            raise NotFound
        fresh = State(
            locale=locale, plan=plan, kind=kind, return_lesson=return_to,
            explanation_only=explanation_only,
        )
        if kind == "revision":
            item = await db.get(RevisionItem, (student.id, lesson.objective_id))
            cfg = await revision.config(db, lesson.objective_id)
            if item is None or item.due_at is None or cfg is None:
                raise NotFound
            plan.revision = revision.pick_items(
                plan.practice, item.step, int(cfg["items_per_review"])
            )
        else:
            fresh.independent_correct = await mastery.independent_correct(
                db, student.id, lesson.objective_id
            )
        state, effects = transition(fresh, Start())
    sess = LessonSession(
        student_id=student.id,
        family_id=student.family_id,
        lesson_id=lesson_id,
        mode=mode,
        locale=state.locale,
        state=state.model_dump(mode="json"),
        metrics={"resumed_from": str(previous.id)} if previous else {},
    )
    db.add(sess)
    await db.commit()
    await db.refresh(sess)
    v = view(sess, await render(db, sess, effects))
    await publish(redis, v)
    return v


async def apply(db: AsyncSession, redis: Redis, sess: LessonSession, event: Event) -> View:
    """Run one engine event and checkpoint it. Rejected events change nothing."""
    previous = State.model_validate(sess.state)
    if isinstance(event, Hint) and previous.question_id:
        previous.plan.hints[previous.question_id] = len(
            await authored_hints(db, previous, previous.question_id)
        )
    state, effects = transition(previous, event)
    if effects and all(e["type"] == "rejected" for e in effects):
        return view(sess, [])
    await _save(db, sess, state)
    if isinstance(event, SetLocale):
        await db.execute(
            update(Student)
            .where(Student.id == sess.student_id)
            .values(preferred_locale=state.locale)
        )
    await db.commit()
    v = view(sess, await render(db, sess, effects))
    await publish(redis, v)
    return v


# ---------------------------------------------------------------- answers


class AnswerResult(BaseModel):
    verdict: Literal["correct", "incorrect", "partial", "needs_confirmation", "ungraded"]
    misconception_tag: str | None = None
    next_action: Literal["continue", "confirm", "ask_again", "none"]
    replayed: bool = False
    attempt_id: uuid.UUID | None = None
    view: View


async def _existing(db: AsyncSession, sess: LessonSession, key: str) -> Attempt | None:
    return await db.scalar(
        select(Attempt).where(Attempt.session_id == sess.id, Attempt.attempt_key == key)
    )


async def attempt_exists(db: AsyncSession, sess: LessonSession, key: str) -> bool:
    return await _existing(db, sess, key) is not None


def _next_action(verdict: str) -> Literal["continue", "confirm", "ask_again", "none"]:
    return "confirm" if verdict == "needs_confirmation" else "continue"


async def _record_and_apply(
    db: AsyncSession,
    redis: Redis,
    sess: LessonSession,
    values: dict[str, Any],
    event: Event,
) -> AnswerResult:
    """Insert the attempt and checkpoint the engine in ONE transaction (ENG-05)."""
    before = State.model_validate(sess.state)
    state, effects = transition(before, event)
    if effects and all(e["type"] == "rejected" for e in effects):
        return AnswerResult(verdict="ungraded", next_action="none", view=view(sess, []))
    # ENG-04 evidence: hints used on this item, and whether the answer was independent.
    values = {
        "hints_used": before.hint_level,
        "independent": values["purpose"] == "practice"
        and before.hint_level == 0
        and not before.recheck,
        **values,
    }
    ins = (
        insert(Attempt)
        .values(id=uuid.uuid4(), session_id=sess.id, student_id=sess.student_id, **values)
        .on_conflict_do_nothing(constraint="attempts_idempotency")
        .returning(Attempt.id)
    )
    attempt_id = (await db.execute(ins)).scalar_one_or_none()
    if attempt_id is None:  # a concurrent request with the same key won
        await db.rollback()
        return await _replay(db, sess, values["attempt_key"])
    await _save(db, sess, state)
    if state.kind == "lesson" and values["verdict"] in ("correct", "incorrect", "ungraded"):
        objective_id = await db.scalar(
            select(ContentItem.objective_id).where(ContentItem.id == values["question_id"])
        )
        if objective_id:
            await mastery.evaluate(db, sess.student_id, objective_id)
    await db.commit()
    v = view(sess, await render(db, sess, effects))
    await publish(redis, v)
    return AnswerResult(
        verdict=values["verdict"],
        misconception_tag=values.get("misconception_tag"),
        next_action=_next_action(values["verdict"]),
        attempt_id=attempt_id,
        view=v,
    )


async def _replay(db: AsyncSession, sess: LessonSession, key: str) -> AnswerResult:
    await db.refresh(sess)  # first: after a rollback its attributes are expired
    a = await _existing(db, sess, key)
    assert a is not None
    return AnswerResult(
        verdict=a.verdict,
        misconception_tag=a.misconception_tag,
        next_action=_next_action(a.verdict),
        replayed=True,
        attempt_id=a.id,
        view=view(sess, []),
    )


async def say_only(db: AsyncSession, sess: LessonSession, key: str) -> list[Message]:
    state = State.model_validate(sess.state)
    return [Message(kind="say", text=ui_text(await packs(db), state.locale, key))]


async def answer(
    db: AsyncSession,
    redis: Redis,
    cfg: Settings,
    sess: LessonSession,
    *,
    text: str,
    attempt_key: str,
    source: Literal["transcript", "typed"],
    disagrees_with: str | None = None,
) -> AnswerResult:
    """Grade the child's own words (typed text, or the provider transcript: VOICE-08).

    `disagrees_with` is the model's paraphrase (tool argument) when it does not match the
    transcript: the transcript is graded and the child is asked to confirm it.
    """
    text = text[:MAX_ANSWER_CHARS]
    if (prior := await _existing(db, sess, attempt_key)) is not None:
        return await _replay(db, sess, prior.attempt_key)
    state = State.model_validate(sess.state)
    lex = Lexicon.from_packs((await packs(db)).values())
    base = {"attempt_key": attempt_key, "answer_source": source, "answer_text": text}

    if state.awaiting == "confirmation" and state.pending is not None:
        said = yes_no(text, lex)
        if said == "no":
            v = await apply(db, redis, sess, ConfirmNo())
            return AnswerResult(verdict="needs_confirmation", next_action="ask_again", view=v)
        if said is None:
            msgs = await say_only(db, sess, "not_understood")
            return AnswerResult(
                verdict="needs_confirmation", next_action="confirm", view=view(sess, msgs)
            )
        item = (await load_items(db, [state.pending.question_id], state.locale))[
            state.pending.question_id
        ]
        confirmed = grade_candidate(state.pending.candidate, item.structure)
        return await _record_and_apply(
            db,
            redis,
            sess,
            {
                **base,
                "question_id": item.id,
                "purpose": state.pending.purpose,
                "parsed": confirmed.parsed,
                "verdict": confirmed.outcome,
                "misconception_tag": confirmed.misconception_tag,
                "grader": "deterministic",
                "evidence": {"confirmed": True},
            },
            Graded(
                question_id=item.id,
                verdict=confirmed.outcome,
                misconception_tag=confirmed.misconception_tag,
                attempt_key=attempt_key,
                route_to=await _gap(db, sess, state, item, confirmed.misconception_tag),
            ),
        )

    if state.awaiting not in ("answer", "reasoning") or state.question_id is None:
        return AnswerResult(verdict="ungraded", next_action="none", view=view(sess, []))
    item = (await load_items(db, [state.question_id], state.locale))[state.question_id]

    if state.awaiting == "reasoning":
        rubric = await _rubric(db, item, state.locale)
        if rubric is None:
            result_verdict, grader, model, conf, evidence, version = (
                "ungraded",
                "none",
                None,
                None,
                {"reason": "no reasoning criterion authored"},
                None,
            )
        else:
            criterion, version = rubric
            r = await grade_reasoning(
                cfg,
                question=str(item.body.get("prompt", "")),
                criterion=criterion,
                explanation=text,
            )
            result_verdict, grader, model, conf, evidence = (
                r.verdict,
                r.grader,
                r.model,
                r.confidence,
                r.evidence,
            )
        return await _record_and_apply(
            db,
            redis,
            sess,
            {
                **base,
                "question_id": item.id,
                "purpose": "reasoning",
                "verdict": result_verdict,
                "grader": grader,
                "grader_model": model,
                "rubric_version": version,
                "confidence": conf,
                "evidence": evidence,
            },
            Graded(question_id=item.id, verdict=result_verdict),
        )

    g: Grade = grade_text(text, item.structure, item.body, lex)
    answer_type = item.structure.get("answer", {}).get("type")
    if g.outcome in ("unsupported", "undecided"):
        # ENG-03 tier 2: free-text answers, and form answers tier 1 could not decide.
        if g.outcome == "undecided" and not cfg.openai_key:
            msgs = await say_only(db, sess, "not_understood_words")
            return AnswerResult(
                verdict="needs_confirmation", next_action="ask_again", view=view(sess, msgs)
            )
        return await _rubric_answer(db, redis, cfg, sess, state, item, text, base, attempt_key)
    if g.outcome == "ask_again":
        key = {"mcq": "not_understood_choice", "form": "not_understood_words"}.get(
            str(answer_type), "not_understood"
        )
        msgs = await say_only(db, sess, key)
        return AnswerResult(
            verdict="needs_confirmation", next_action="ask_again", view=view(sess, msgs)
        )
    verdict, candidate = g.outcome, g.candidate
    extra: dict[str, Any] = {}
    if disagrees_with is not None and verdict != "needs_confirmation":
        # VOICE-08: the transcript is graded, and the child confirms what was heard.
        extra = {"model_paraphrase_disagreed": True}
        verdict, candidate = "needs_confirmation", g.parsed.get("raw") or g.parsed.get("option")
    assert state.purpose is not None
    return await _record_and_apply(
        db,
        redis,
        sess,
        {
            **base,
            "question_id": item.id,
            "purpose": state.purpose,
            "parsed": g.parsed,
            "verdict": verdict,
            "misconception_tag": None if verdict == "needs_confirmation" else g.misconception_tag,
            "grader": "deterministic",
            "evidence": extra,
        },
        Graded(
            question_id=item.id,
            verdict=verdict,
            misconception_tag=g.misconception_tag,
            candidate=candidate,
            attempt_key=attempt_key,
            route_to=await _gap(db, sess, state, item, g.misconception_tag)
            if verdict == "incorrect"
            else None,
        ),
    )


async def _gap(
    db: AsyncSession, sess: LessonSession, state: State, item: Item, tag: str | None
) -> str | None:
    """Gap routing: the authored `gap` of this misconception, if that prerequisite isn't
    mastered yet (ADR-0007). Only a first diagnostic answer can route."""
    if tag is None or state.purpose != "diagnostic" or state.recheck or state.kind != "lesson":
        return None
    for m in item.structure.get("misconceptions", []):
        if m.get("tag") == tag and m.get("gap"):
            if not await mastery.mastered(db, sess.student_id, str(m["gap"])):
                return str(m["gap"])
    return None


class LocaleResult(BaseModel):
    switched: bool
    locale: str
    view: View


async def switch_locale(
    db: AsyncSession, redis: Redis, sess: LessonSession, target: str
) -> LocaleResult:
    """SCN-LANG-01/02, LANG-03/04: an explicit request only. A supported target keeps the same
    block, question and state in the new locale; a planned one (mr-IN, es) gets its authored
    limitation message and an offer, and nothing changes."""
    state = State.model_validate(sess.state)
    all_packs = await packs(db)
    pack = all_packs.get(target)
    if pack is not None and pack.get("status") == "supported":
        v = await apply(db, redis, sess, SetLocale(locale=target))
        if v.messages:
            return LocaleResult(switched=True, locale=target, view=v)
        return LocaleResult(switched=False, locale=state.locale, view=view(sess, []))
    if pack is not None and pack.get("status") == "planned":
        text = (pack.get("limitation_message") or {}).get(state.locale) or ui_text(
            all_packs, state.locale, "unsupported_locale"
        )
    else:
        text = ui_text(all_packs, state.locale, "unsupported_locale")
    return LocaleResult(
        switched=False, locale=state.locale, view=view(sess, [Message(kind="say", text=text)])
    )


class DoubtResult(BaseModel):
    matched: bool
    block_id: str | None = None
    method: str | None = None
    view: View


async def doubt(
    db: AsyncSession, redis: Redis, cfg: Settings, sess: LessonSession, question: str
) -> DoubtResult:
    """A child's question (SCN-SCI-01, ADR-0008): answer only from served content, else the
    authored "no reviewed lesson yet" reply and a gap-log row. Science adds a prediction."""
    question = question[:MAX_ANSWER_CHARS]
    state = State.model_validate(sess.state)
    student = await db.get(Student, sess.student_id)
    assert student is not None
    all_packs = await packs(db)
    stop = set((all_packs.get(state.locale, {}).get("phrases") or {}).get("stopwords", []))
    lesson = await db.get(Lesson, sess.lesson_id)
    assert lesson is not None
    match, best = await retrieval.find(
        db, cfg, student, state.locale, question, stop, prefer_objective=lesson.objective_id
    )
    if match is None:
        subject = await subject_of(db, lesson.objective_id)
        db.add(
            DoubtGap(
                student_id=sess.student_id,
                session_id=sess.id,
                subject=subject,
                locale=state.locale,
                question_text=question,
                best_score=best,
            )
        )
        await db.commit()
        return DoubtResult(
            matched=False, view=view(sess, await say_only(db, sess, "no_reviewed_lesson"))
        )
    follow_up = None
    if match.subject == "science":
        transfer = await db.scalar(
            select(ContentItem.id)
            .where(
                ContentItem.objective_id == match.objective_id,
                ContentItem.kind == "transfer_question",
            )
            .order_by(ContentItem.position)
            .limit(1)
        )
        if transfer and (await load_items(db, [transfer], state.locale)).get(transfer):
            follow_up = transfer
    v = await apply(db, redis, sess, Doubt(block_id=match.item_id, follow_up_id=follow_up))
    if not v.messages:  # rejected (e.g. during a test): still answer, without the follow-up
        item = (await load_items(db, [match.item_id], state.locale)).get(match.item_id)
        msgs = (
            [
                Message(
                    kind="block",
                    item_kind=item.kind,
                    block_id=item.id,
                    body=item.body,
                    is_draft=item.is_draft,
                )
            ]
            if item
            else []
        )
        v = view(sess, msgs)
    return DoubtResult(matched=True, block_id=match.item_id, method=match.method, view=v)


async def _rubric(
    db: AsyncSession, question: Item, locale: str, kind: str = "reasoning"
) -> tuple[str, int] | None:
    """The authored rubric criterion of `kind` (answer | reasoning | transfer) for a question."""
    rid = f"{question.objective_id}.rubric"
    rubric = (await load_items(db, [rid], locale)).get(rid)
    if rubric is None:
        return None
    for c in rubric.structure.get("criteria", []):
        if c.get("kind") == kind:
            return str(rubric.body.get("criteria", {}).get(c["id"], c["id"])), rubric.version
    return None


async def subject_of(db: AsyncSession, objective_id: str) -> str:
    subject = await db.scalar(
        select(Textbook.subject_id)
        .join(Chapter, Chapter.textbook_id == Textbook.id)
        .join(Topic, Topic.chapter_id == Chapter.id)
        .join(Objective, Objective.topic_id == Topic.id)
        .where(Objective.id == objective_id)
    )
    return str(subject or "mathematics")


async def _rubric_answer(
    db: AsyncSession,
    redis: Redis,
    cfg: Settings,
    sess: LessonSession,
    state: State,
    item: Item,
    text: str,
    base: dict[str, Any],
    attempt_key: str,
) -> AnswerResult:
    """Grade a free-text answer with the rubric grader against the authored criterion (transfer
    questions use the transfer criterion). Without a key: stored `ungraded`, never assumed."""
    assert state.purpose is not None
    kind = "transfer" if state.purpose == "transfer" else "answer"
    rubric = await _rubric(db, item, state.locale, kind)
    if rubric is None:
        verdict, grader, model, conf, evidence, version = (
            "ungraded",
            "none",
            None,
            None,
            {"reason": f"no {kind} criterion authored"},
            None,
        )
    else:
        criterion, version = rubric
        r = await grade_with_rubric(
            cfg,
            subject=await subject_of(db, item.objective_id),
            question=str(item.body.get("prompt", "")),
            criterion=criterion,
            answer=text,
        )
        verdict, grader, model, conf, evidence = (
            r.verdict,
            r.grader,
            r.model,
            r.confidence,
            r.evidence,
        )
    return await _record_and_apply(
        db,
        redis,
        sess,
        {
            **base,
            "question_id": item.id,
            "purpose": state.purpose,
            "verdict": verdict,
            "grader": grader,
            "grader_model": model,
            "rubric_version": version,
            "confidence": conf,
            "evidence": evidence,
        },
        Graded(question_id=item.id, verdict=verdict, attempt_key=attempt_key),
    )
