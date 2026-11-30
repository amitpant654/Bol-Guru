"""Student tools exposed to the voice model (SPEC §6.1, VOICE-06, SAFE-04).

Every call is validated with Pydantic, authorized against the voice session it arrived on, and
executed through app/tutor/service.py. The model never commits state itself: the engine picks
questions, the server grades the provider transcript (VOICE-08), and results are authored text.
"""

import json
import logging
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.content.serve import supported_locales
from app.grading.numbers import Lexicon, parse_answer
from app.models import Lesson, LessonSession, ObjectiveCompletion, ObjectiveMastery
from app.tutor import service
from app.tutor.engine import (
    ContentStep,
    Hint,
    Next,
    Repeat,
    StartTest,
    State,
    Stop,
    transition,
)

log = logging.getLogger("app.tutor.tools")
MAX_TEXT = service.MAX_ANSWER_CHARS


@dataclass(frozen=True)
class Transcript:
    """The provider's input transcription of the child's latest turn (VOICE-08)."""

    item_id: str
    text: str
    mean_logprob: float | None = None  # REL-02: from the transcription's logprobs, if sent
    question_interrupted: bool = False  # REL-04: the question's reading was cut short
    heard_at: datetime | None = None  # when the speaker started (schedule confirmation, §6.2)


# ponytail: one global threshold, calibrated on the @live audio suite; per-locale if it drifts.
LOW_CONFIDENCE_LOGPROB = -1.0


@dataclass
class Ctx:
    db: AsyncSession
    redis: Redis
    cfg: Settings
    sess: LessonSession
    transcript: Transcript | None


# ---------------------------------------------------------------- argument models


class LessonContextArgs(BaseModel):
    locale: str | None = Field(
        default=None, max_length=16, description="Switch language, e.g. hi-IN"
    )


class NoArgs(BaseModel):
    pass


class NextQuestionArgs(BaseModel):
    purpose: Literal["diagnostic", "practice", "transfer", "assessment"]


class EvaluateArgs(BaseModel):
    question_id: str = Field(max_length=160)
    attempt_key: str = Field(max_length=64)
    answer_text: str | None = Field(default=None, max_length=MAX_TEXT)
    reasoning_text: str | None = Field(default=None, max_length=MAX_TEXT)


class RemediationArgs(BaseModel):
    kind: Literal["hint", "misconception"]
    question_id: str | None = Field(default=None, max_length=160)
    misconception_tag: str | None = Field(default=None, max_length=64)


class ContentStepArgs(BaseModel):
    block_id: str = Field(max_length=160)
    step_index: int = Field(ge=0, le=100)
    question_id: str | None = Field(default=None, max_length=160)


class DoubtArgs(BaseModel):
    question: str = Field(min_length=1, max_length=300)


class EndArgs(BaseModel):
    reason: Literal["completed", "child_requested", "timeout", "error"]


# ---------------------------------------------------------------- helpers


def say_lines(v: service.View) -> list[str]:
    """What the model may say: the authored text of the messages, in order."""
    out: list[str] = []
    for m in v.messages:
        if m.text:
            out.append(m.text)
        elif m.body:
            for key in ("title", "text", "remediation", "problem", "prompt"):
                if m.body.get(key):
                    out.append(str(m.body[key]))
            if m.item_kind in {"explanation_step", "worked_example"} and m.body.get("caption"):
                out.append(str(m.body["caption"]))
            if v.tutor_mode != "ASSESSMENT" and isinstance(m.body.get("fraction_visual"), dict):
                out.append(str(m.body["fraction_visual"]["caption"]))
            out += [str(s) for s in m.body.get("steps", [])]
            if m.item_kind == "worked_example" and m.body.get("answer"):
                out.append(f"Answer: {m.body['answer']}")
            if m.body.get("options"):
                out.append("Options: " + " / ".join(str(o) for o in m.body["options"]))
    return out


async def _snapshot(c: Ctx) -> dict[str, Any]:
    state = State.model_validate(c.sess.state)
    _, effects = transition(state, Repeat())
    v = service.view(c.sess, await service.render(c.db, c.sess, effects))
    return _result(v)


def _result(v: service.View, **extra: Any) -> dict[str, Any]:
    return {
        "phase": v.phase,
        "mode": v.tutor_mode,
        "locale": v.locale,
        "awaiting": v.awaiting,
        "question_id": v.question_id,
        "block_id": v.block_id,
        "seq": v.seq,
        "state_version": v.state_version,
        "say": say_lines(v),
        **extra,
    }


async def _apply(c: Ctx, event: Any) -> dict[str, Any]:
    v = await service.apply(c.db, c.redis, c.sess, event)
    if not v.messages:
        return {"error": "not_allowed_now", **(await _snapshot(c))}
    return _result(v)


# ---------------------------------------------------------------- tools


async def get_lesson_context(c: Ctx, a: LessonContextArgs) -> dict[str, Any]:
    state = State.model_validate(c.sess.state)
    if a.locale and a.locale != state.locale:
        r = await service.switch_locale(c.db, c.redis, c.sess, a.locale)
        if not r.switched:
            return {
                "error": "unsupported_locale",
                "supported": await supported_locales(c.db),
                "say": say_lines(r.view),
            }
        return _result(r.view)
    out = await _snapshot(c)
    lesson = await c.db.get(Lesson, c.sess.lesson_id)
    out["objective_id"] = lesson.objective_id if lesson else None
    return out


async def get_student_progress(c: Ctx, _: NoArgs) -> dict[str, Any]:
    lesson = await c.db.get(Lesson, c.sess.lesson_id)
    assert lesson is not None
    sid, oid = c.sess.student_id, lesson.objective_id
    comp = await c.db.get(ObjectiveCompletion, (sid, oid))
    mast = await c.db.get(ObjectiveMastery, (sid, oid))
    return {
        "objective_id": oid,
        "completion": {"blocks_completed": comp.blocks_completed, "blocks_total": comp.blocks_total}
        if comp
        else None,
        "mastery": {"mastered": mast.mastered} if mast else None,
        "this_session": await service.summary(c.db, c.sess),
    }


async def get_next_question(c: Ctx, a: NextQuestionArgs) -> dict[str, Any]:
    state = State.model_validate(c.sess.state)
    if a.purpose == "assessment" and state.mode != "ASSESSMENT":
        return await _apply(c, StartTest())
    if state.awaiting == "next":
        return await _apply(c, Next())
    return {"note": "the current question is still open; ask it again", **(await _snapshot(c))}


async def evaluate_answer(c: Ctx, a: EvaluateArgs) -> dict[str, Any]:
    state = State.model_validate(c.sess.state)
    current = state.pending.question_id if state.pending else state.question_id
    key = f"item:{c.transcript.item_id}:{a.question_id}"[:200] if c.transcript else ""
    if key and await service.attempt_exists(c.db, c.sess, key):
        # Already graded this spoken answer (a repeated or late call): replay the result.
        r = await service.answer(
            c.db,
            c.redis,
            c.cfg,
            c.sess,
            text=c.transcript.text if c.transcript else "",
            attempt_key=key,
            source="transcript",
        )
        return {
            "verdict": r.verdict,
            "misconception_tag": r.misconception_tag,
            "next_action": r.next_action,
            "replayed": True,
            **(await _snapshot(c)),
        }
    if a.question_id != current:
        return {"error": "not_current_question", "question_id": current}
    if (
        c.transcript is not None
        and c.transcript.question_interrupted
        and state.mode == "ASSESSMENT"
    ):
        # REL-04: in a test, an answer only counts once the question was fully heard.
        return {
            "error": "question_not_fully_delivered",
            "say": ["Read the question again, fully, then wait for the answer."],
            **(await _snapshot(c)),
        }
    if (
        c.transcript is not None
        and c.transcript.mean_logprob is not None
        and c.transcript.mean_logprob < LOW_CONFIDENCE_LOGPROB
    ):
        # REL-02: unclear audio is never graded on a guess; ask again.
        line = service.ui_text(await service.packs(c.db), state.locale, "low_confidence")
        return {
            "verdict": "needs_confirmation",
            "next_action": "ask_again",
            "reason": "low_confidence_transcript",
            **(await _snapshot(c)),
            "say": [line],
        }
    if c.transcript is None or not c.transcript.text.strip():
        # VOICE-08: never grade the model's paraphrase. Ask the child to say it again.
        return {
            "verdict": "needs_confirmation",
            "next_action": "ask_again",
            "reason": "no transcript of the child's answer",
            **(await _snapshot(c)),
        }
    disagrees: str | None = None
    if state.awaiting == "answer" and a.answer_text:
        lex = Lexicon.from_packs((await service.packs(c.db)).values())
        heard, claimed = parse_answer(c.transcript.text, lex), parse_answer(a.answer_text, lex)
        if heard.status == claimed.status == "value" and heard.value != claimed.value:
            disagrees = a.answer_text
    # ADR-0006 §5: the key is derived from the transcript item, so one spoken answer is graded
    # once however many times (or with whatever keys) the model asks.
    r = await service.answer(
        c.db,
        c.redis,
        c.cfg,
        c.sess,
        text=c.transcript.text,
        attempt_key=key,
        source="transcript",
        disagrees_with=disagrees,
    )
    blocks = [m.block_id for m in r.view.messages if m.block_id]
    return {
        "verdict": r.verdict,
        "misconception_tag": r.misconception_tag,
        "feedback_block_id": blocks[0] if blocks else None,
        "next_action": r.next_action,
        "replayed": r.replayed,
        **(_result(r.view) if r.view.messages else await _snapshot(c)),
    }


async def get_remediation(c: Ctx, a: RemediationArgs) -> dict[str, Any]:
    state = State.model_validate(c.sess.state)
    if a.kind == "hint":
        return await _apply(c, Hint())
    if not a.misconception_tag or a.misconception_tag not in state.tags_seen:
        return {"error": "no_such_misconception_in_this_lesson", "seen": state.tags_seen}
    block = state.plan.misconceptions.get(a.misconception_tag)
    items = await service.load_items(c.db, [block] if block else [], state.locale)
    item = items.get(block or "")
    if item is None:
        return {"error": "no_authored_remediation"}
    return {"block_id": item.id, "say": [str(item.body.get("remediation", ""))]}


async def set_authored_content_step(c: Ctx, a: ContentStepArgs) -> dict[str, Any]:
    """UX-01/05: move the on-screen highlight (the engine validates block and step)."""
    state = State.model_validate(c.sess.state)
    _, effects = transition(state, ContentStep(block_id=a.block_id, step_index=a.step_index))
    if effects and all(e["type"] == "rejected" for e in effects):
        return {
            "error": effects[0]["reason"],
            "block_id": state.block_id,
            "step_index": state.content_step,
        }
    v = await service.apply(
        c.db, c.redis, c.sess, ContentStep(block_id=a.block_id, step_index=a.step_index)
    )
    return {"ack": True, "seq": v.seq, "state_version": v.state_version}


async def end_lesson(c: Ctx, a: EndArgs) -> dict[str, Any]:
    state = State.model_validate(c.sess.state)
    if state.phase == "ENDED":
        return {"ended": True, "summary": await service.summary(c.db, c.sess)}
    event = (
        Next() if a.reason == "completed" and state.phase == "SUMMARY" else Stop(reason=a.reason)
    )
    out = await _apply(c, event)
    out["summary"] = await service.summary(c.db, c.sess)
    return out


async def find_reviewed_answer(c: Ctx, a: DoubtArgs) -> dict[str, Any]:
    """ADR-0008 (addition to SPEC §6.1): the child's own words when we have them."""
    question = c.transcript.text if c.transcript and c.transcript.text.strip() else a.question
    r = await service.doubt(c.db, c.redis, c.cfg, c.sess, question)
    return {"matched": r.matched, "block_id": r.block_id, **_result(r.view)}


Handler = Callable[[Ctx, Any], Awaitable[dict[str, Any]]]
TOOLS: dict[str, tuple[type[BaseModel], Handler, str]] = {
    "get_lesson_context": (
        LessonContextArgs,
        get_lesson_context,
        "Current lesson state and the authored text you may say now. "
        "Pass locale to switch language.",
    ),
    "get_student_progress": (
        NoArgs,
        get_student_progress,
        "This student's verified completion and mastery for the lesson objective.",
    ),
    "get_next_question": (
        NextQuestionArgs,
        get_next_question,
        "Advance the lesson. The engine picks the next block or question; read it as given.",
    ),
    "evaluate_answer": (
        EvaluateArgs,
        evaluate_answer,
        "Call after every answer or explanation the child gives. The server grades the child's "
        "own words; say the returned text.",
    ),
    "get_remediation": (
        RemediationArgs,
        get_remediation,
        "A hint (next level) or the authored remediation for a misconception the server tagged.",
    ),
    "set_authored_content_step": (
        ContentStepArgs,
        set_authored_content_step,
        "Call as you explain each step of the current authored block (step_index from 0), so "
        "the screen highlights it.",
    ),
    "find_reviewed_answer": (
        DoubtArgs,
        find_reviewed_answer,
        "When the child asks a question about the topic, call this. It answers only from reviewed "
        "lesson content; if it returns matched=false, say exactly its text and go on.",
    ),
    "end_lesson": (
        EndArgs,
        end_lesson,
        "End the lesson (completed, or the child asked to stop). Returns the verified summary.",
    ),
}
# SAFE-04: tool allow-list for student_lesson sessions. parent_assistant sessions use only
# app/parent_tools.py (its own registry and dispatch), so neither purpose can reach the other's.
TOOLS_BY_PURPOSE: dict[str, list[str]] = {"student_lesson": list(TOOLS)}


def tool_definitions(purpose: str) -> list[dict[str, Any]]:
    out = []
    for name in TOOLS_BY_PURPOSE[purpose]:
        model, _, description = TOOLS[name]
        schema = model.model_json_schema()
        schema.pop("title", None)
        out.append(
            {"type": "function", "name": name, "description": description, "parameters": schema}
        )
    return out


async def dispatch(
    db: AsyncSession,
    redis: Redis,
    cfg: Settings,
    session_id: uuid.UUID,
    purpose: str,
    name: str,
    raw_args: str,
    transcript: Transcript | None,
) -> dict[str, Any]:
    """Validate, authorize and run one tool call. Never raises for bad input: the model gets an
    error object it can recover from."""
    if name not in TOOLS_BY_PURPOSE.get(purpose, []):
        return {"error": "tool_not_allowed"}
    model, handler, _ = TOOLS[name]
    try:
        args = model.model_validate(json.loads(raw_args or "{}"))
    except (ValidationError, json.JSONDecodeError) as exc:
        return {"error": "invalid_arguments", "detail": str(exc)[:300]}
    sess = await db.scalar(
        select(LessonSession).where(LessonSession.id == session_id, LessonSession.mode == "voice")
    )
    if sess is None or sess.status == "ended" and name != "end_lesson":
        return {"error": "session_not_active"}
    try:
        return await handler(Ctx(db, redis, cfg, sess, transcript), args)
    except service.Conflict:
        await db.rollback()
        return {"error": "state_changed_retry"}
