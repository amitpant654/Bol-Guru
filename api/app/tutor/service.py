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
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.content.serve import DRAFT_BADGE, allowed_statuses
from app.grading.grade import Grade, grade_candidate, grade_text
from app.grading.numbers import Lexicon, yes_no
from app.grading.rubric import grade_reasoning
from app.models import (
    Attempt,
    Chapter,
    ContentItem,
    ContentVariant,
    LanguagePack,
    Lesson,
    LessonSession,
    Objective,
    Student,
    Textbook,
    Topic,
)
from app.tutor.engine import (
    ConfirmNo,
    Effect,
    Event,
    Graded,
    Plan,
    Repeat,
    Start,
    State,
    Stop,
    resume_from,
    transition,
)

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


async def build_plan(db: AsyncSession, objective_id: str, locale: str) -> Plan:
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
    for item_id, it in (await load_items(db, plan.practice, locale)).items():
        plan.hints[item_id] = len(it.body.get("hints", []))
    # SCN-TEST-01: the chapter test is the first TEST_SIZE assessment questions of the
    # objective's chapter, in authored order.
    chapter_id = await db.scalar(
        select(Topic.chapter_id)
        .join(Objective, Objective.topic_id == Topic.id)
        .where(Objective.id == objective_id)
    )
    test = await db.scalars(
        select(ContentItem.id)
        .join(Objective, Objective.id == ContentItem.objective_id)
        .join(Topic, Topic.id == Objective.topic_id)
        .where(
            Topic.chapter_id == chapter_id,
            ContentItem.kind == "assessment_question",
            ContentItem.id.in_(served),
        )
        .order_by(Topic.position, Objective.position, ContentItem.position)
        .limit(TEST_SIZE)
    )
    plan.test = list(test)
    return plan


# ---------------------------------------------------------------- view


class Message(BaseModel):
    kind: Literal["say", "block", "question", "hint", "summary"]
    text: str | None = None
    item_kind: str | None = None
    block_id: str | None = None
    question_id: str | None = None
    body: dict[str, Any] | None = None
    is_draft: bool = False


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
    seq: int
    state_version: int
    draft_badge: str
    test: TestProgress | None
    messages: list[Message]


def _question_body(item: Item) -> dict[str, Any]:
    # Never the answer key: only what the child is shown.
    return {k: v for k, v in item.body.items() if k in ("prompt", "options")}


async def summary(db: AsyncSession, sess: LessonSession) -> dict[str, Any]:
    """A verified summary: only figures computed from persisted attempts and the checkpoint."""
    state = State.model_validate(sess.state)
    rows = list(await db.scalars(select(Attempt).where(Attempt.session_id == sess.id)))
    graded = [a for a in rows if a.verdict in ("correct", "incorrect", "partial")]
    tags = sorted({a.misconception_tag for a in rows if a.misconception_tag})
    out: dict[str, Any] = {
        "answers_graded": len(graded),
        "answers_correct": sum(a.verdict == "correct" for a in graded),
        "misconceptions": tags,
        "evidence_attempt_ids": [str(a.id) for a in rows],
    }
    if state.test_results:
        out["test"] = {
            "correct": sum(r.verdict == "correct" for r in state.test_results),
            "answered": len(state.test_results),
            "total": len(state.plan.test),
        }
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
                        body=item.body,
                        is_draft=item.is_draft,
                    )
                )
            elif t == "ask":
                out.append(
                    Message(
                        kind="question",
                        item_kind=item.kind,
                        question_id=item.id,
                        body=_question_body(item),
                        is_draft=item.is_draft,
                    )
                )
            else:
                hints = item.body.get("hints", [])
                level = int(e["level"])
                if 0 < level <= len(hints):
                    out.append(
                        Message(
                            kind="hint",
                            question_id=item.id,
                            text=str(hints[level - 1]),
                            is_draft=item.is_draft,
                        )
                    )
        elif t == "summary":
            out.append(Message(kind="summary", body=await summary(db, sess)))
    return out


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
        status=sess.status,
        phase=state.phase,
        tutor_mode=state.mode,
        awaiting=state.awaiting,
        question_id=state.question_id,
        block_id=state.block_id,
        seq=state.seq,
        state_version=sess.state_version,
        draft_badge=DRAFT_BADGE,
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
    """Optimistic write of the checkpoint. Raises Conflict if someone wrote first."""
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


async def lesson_for(db: AsyncSession, student: Student, lesson_id: str) -> Lesson:
    lesson = await db.get(Lesson, lesson_id)
    if lesson is None or not await visible_objective(db, student, lesson.objective_id):
        raise NotFound
    return lesson


async def resumable(db: AsyncSession, student: Student, lesson_id: str) -> LessonSession | None:
    """The latest session of this lesson, if it stopped or paused before the end (ENG-06)."""
    latest = await db.scalar(
        select(LessonSession)
        .where(LessonSession.student_id == student.id, LessonSession.lesson_id == lesson_id)
        .order_by(LessonSession.started_at.desc())
        .limit(1)
    )
    if latest is None:
        return None
    state = State.model_validate(latest.state)
    return latest if state.resume_phase is not None else None


async def start(
    db: AsyncSession,
    redis: Redis,
    student: Student,
    lesson_id: str,
    locale: str,
    mode: Literal["text", "voice"],
    resume: bool,
) -> View:
    lesson = await lesson_for(db, student, lesson_id)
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
    previous = await resumable(db, student, lesson_id) if resume else None
    if previous is not None:
        state, effects = transition(resume_from(State.model_validate(previous.state)), Repeat())
        effects.insert(0, {"type": "say", "key": "resumed", "params": {}})
    else:
        state, effects = transition(
            State(locale=locale, plan=await build_plan(db, lesson.objective_id, locale)), Start()
        )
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
    state, effects = transition(State.model_validate(sess.state), event)
    if effects and all(e["type"] == "rejected" for e in effects):
        return view(sess, [])
    await _save(db, sess, state)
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
    state, effects = transition(State.model_validate(sess.state), event)
    if effects and all(e["type"] == "rejected" for e in effects):
        return AnswerResult(verdict="ungraded", next_action="none", view=view(sess, []))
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
    a = await _existing(db, sess, key)
    assert a is not None
    await db.refresh(sess)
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
    if g.outcome == "unsupported":
        return AnswerResult(verdict="ungraded", next_action="none", view=view(sess, []))
    if g.outcome == "ask_again":
        msgs = await say_only(db, sess, "not_understood")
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
        ),
    )


async def _rubric(db: AsyncSession, question: Item, locale: str) -> tuple[str, int] | None:
    rid = f"{question.objective_id}.rubric"
    rubric = (await load_items(db, [rid], locale)).get(rid)
    if rubric is None:
        return None
    for c in rubric.structure.get("criteria", []):
        if c.get("kind") == "reasoning":
            return str(rubric.body.get("criteria", {}).get(c["id"], c["id"])), rubric.version
    return None
