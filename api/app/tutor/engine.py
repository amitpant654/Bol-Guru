"""The tutoring engine (ENG-01, ENG-02, ENG-06): a deterministic, pure state machine.

`transition(state, event) -> (state', effects)`. No I/O, no clock, no randomness. Grading
happens outside (app/tutor/service.py) and arrives here as a `Graded` event; effects tell
the caller what to show or say. The lesson plan (ordered item ids) is part of the state, so
a checkpoint resumes exactly even if content changes later.

Flow for one lesson (one objective):

    GREETING --next--> DIAGNOSTIC (diagnostic questions, in authored order)
      correct                 -> next diagnostic; after the last one: reasoning check
      incorrect               -> REMEDIATE (misconception block if tagged, worked example)
      REMEDIATE --next-->        RECHECK (same question again)
      RECHECK correct         -> reasoning check ("Kaise nikala?")
      RECHECK incorrect       -> REMEDIATE again, at most MAX_RECHECKS times, then
                                 EXPLAIN (authored steps) --next--> QUESTION (practice)
    reasoning answered        -> QUESTION (transfer problem)
    transfer answered         -> SUMMARY --next--> ENDED

    needs_confirmation        -> EVALUATE (awaiting yes/no); yes grades the candidate,
                                 no asks the same question again
    test (any time)           -> ASSESS in ASSESSMENT mode: the chapter test, one question
                                 at a time, no hints or remediation; then SUMMARY
    pause / stop              -> PAUSED / ENDED, remembering where to resume (ENG-06)

Mastery (ENG-04) is not decided here: it arrives in Phase 3.
"""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field

Phase = Literal[
    "GREETING",
    "DIAGNOSTIC",
    "EXPLAIN",
    "QUESTION",
    "EVALUATE",
    "REMEDIATE",
    "RECHECK",
    "ASSESS",
    "SUMMARY",
    "PAUSED",
    "ENDED",
]
Mode = Literal["TEACHING", "ASSESSMENT"]
Purpose = Literal["diagnostic", "practice", "transfer", "assessment", "reasoning"]
Verdict = Literal["correct", "incorrect", "partial", "needs_confirmation", "ungraded"]
Awaiting = Literal["answer", "reasoning", "confirmation", "next"]
MAX_RECHECKS = 2
ANSWER_PHASES = {"DIAGNOSTIC", "QUESTION", "RECHECK", "ASSESS"}


class Plan(BaseModel):
    diagnostic: list[str] = []
    steps: list[str] = []
    examples: list[str] = []
    practice: list[str] = []
    transfer: list[str] = []
    test: list[str] = []
    misconceptions: dict[str, str] = {}  # tag -> misconception item id
    hints: dict[str, int] = {}  # question id -> number of authored hints


class Pending(BaseModel):
    question_id: str
    candidate: str  # the parsed value the child is asked to confirm, e.g. "1/3"
    purpose: Purpose


class TestResult(BaseModel):
    question_id: str
    verdict: Verdict
    attempt_key: str


class State(BaseModel):
    phase: Phase = "GREETING"
    mode: Mode = "TEACHING"
    locale: str
    plan: Plan
    awaiting: Awaiting | None = "next"
    block_id: str | None = None
    question_id: str | None = None
    purpose: Purpose | None = None
    pending: Pending | None = None
    hint_level: int = 0
    rechecks: int = 0
    diag_index: int = 0
    step_index: int = 0
    practice_index: int = 0
    test_index: int = 0
    test_results: list[TestResult] = []
    tags_seen: list[str] = []
    confirm_phase: Phase | None = None  # phase to return to after a yes/no confirmation
    resume_phase: Phase | None = None  # set by pause/stop (ENG-06)
    resume_awaiting: Awaiting | None = None
    seq: int = 0


# ---------------------------------------------------------------- events


class Start(BaseModel):
    type: Literal["start"] = "start"


class Next(BaseModel):
    type: Literal["next"] = "next"


class Graded(BaseModel):
    type: Literal["graded"] = "graded"
    question_id: str
    verdict: Verdict
    misconception_tag: str | None = None
    candidate: str | None = None  # parsed value, for needs_confirmation
    attempt_key: str = ""


class ConfirmNo(BaseModel):
    type: Literal["confirm_no"] = "confirm_no"


class Hint(BaseModel):
    type: Literal["hint"] = "hint"


class Repeat(BaseModel):
    type: Literal["repeat"] = "repeat"


class Pause(BaseModel):
    type: Literal["pause"] = "pause"


class Resume(BaseModel):
    type: Literal["resume"] = "resume"


class Stop(BaseModel):
    type: Literal["stop"] = "stop"
    reason: Literal["completed", "child_requested", "timeout", "error"] = "child_requested"


class StartTest(BaseModel):
    type: Literal["start_test"] = "start_test"


class SetLocale(BaseModel):
    type: Literal["set_locale"] = "set_locale"
    locale: str


Event = Annotated[
    Start
    | Next
    | Graded
    | ConfirmNo
    | Hint
    | Repeat
    | Pause
    | Resume
    | Stop
    | StartTest
    | SetLocale,
    Field(discriminator="type"),
]
Effect = dict[str, Any]


# ---------------------------------------------------------------- helpers


def _say(key: str, **params: str) -> Effect:
    return {"type": "say", "key": key, "params": params}


def _ask(s: State, question_id: str, purpose: Purpose, phase: Phase) -> Effect:
    s.phase, s.question_id, s.purpose = phase, question_id, purpose
    s.block_id, s.awaiting, s.hint_level, s.pending = question_id, "answer", 0, None
    return {"type": "ask", "question_id": question_id, "purpose": purpose}


def _show(s: State, block_id: str, phase: Phase) -> Effect:
    s.phase, s.block_id, s.awaiting = phase, block_id, "next"
    return {"type": "show", "block_id": block_id}


def _summary(s: State) -> list[Effect]:
    s.phase, s.awaiting, s.question_id, s.purpose, s.pending = "SUMMARY", "next", None, None, None
    s.mode = "TEACHING"
    return [_say("summary"), {"type": "mode", "mode": "TEACHING"}, {"type": "summary"}]


def _after_reasoning(s: State) -> list[Effect]:
    if s.plan.transfer:
        s.rechecks = 0
        return [_say("transfer_intro"), _ask(s, s.plan.transfer[0], "transfer", "QUESTION")]
    return _summary(s)


def _reasoning(s: State) -> list[Effect]:
    if s.question_id is None:
        return _after_reasoning(s)
    s.phase, s.purpose, s.awaiting, s.pending = "QUESTION", "reasoning", "reasoning", None
    return [{"type": "ask_reasoning", "question_id": s.question_id}, _say("reasoning_prompt")]


def _next_diagnostic_or_reasoning(s: State) -> list[Effect]:
    s.diag_index += 1
    if s.diag_index < len(s.plan.diagnostic):
        return [_ask(s, s.plan.diagnostic[s.diag_index], "diagnostic", "DIAGNOSTIC")]
    return _reasoning(s)


def _next_test_question(s: State) -> list[Effect]:
    if s.test_index < len(s.plan.test):
        return [_ask(s, s.plan.test[s.test_index], "assessment", "ASSESS")]
    return _summary(s)


def _remediate(s: State, tag: str | None) -> list[Effect]:
    effects: list[Effect] = []
    block = s.plan.misconceptions.get(tag or "")
    if block:
        effects.append({"type": "show", "block_id": block})
    if s.plan.examples:
        effects.append({"type": "show", "block_id": s.plan.examples[0]})
    s.phase, s.awaiting = "REMEDIATE", "next"
    s.block_id = s.plan.examples[0] if s.plan.examples else block
    return effects


def _wrong_in_teaching(s: State, tag: str | None) -> list[Effect]:
    if tag and tag not in s.tags_seen:
        s.tags_seen.append(tag)
    if s.purpose == "transfer":
        return [_say("incorrect"), *_summary(s)]
    if s.rechecks >= MAX_RECHECKS:
        # Remediation did not land: teach the authored steps (once), then practise.
        s.rechecks = 0
        if s.purpose == "practice":
            s.practice_index += 1
            return [_say("incorrect"), *_to_practice_or_reasoning(s)]
        if s.plan.steps:
            s.step_index = 0
            return [_say("incorrect"), _show(s, s.plan.steps[0], "EXPLAIN")]
        return _to_practice_or_reasoning(s)
    return [_say("incorrect"), *_remediate(s, tag)]


def _to_practice_or_reasoning(s: State) -> list[Effect]:
    if s.practice_index < len(s.plan.practice):
        return [_ask(s, s.plan.practice[s.practice_index], "practice", "QUESTION")]
    return _reasoning(s)


def _graded(s: State, e: Graded) -> list[Effect]:
    if e.question_id != s.question_id or s.awaiting not in ("answer", "reasoning", "confirmation"):
        return [{"type": "rejected", "reason": "not_awaiting_this_question"}]
    if s.awaiting == "reasoning":
        s.pending = None
        key = "reasoning_ungraded" if e.verdict == "ungraded" else "reasoning_saved"
        return [_say(key), *_after_reasoning(s)]
    if e.verdict == "needs_confirmation":
        assert s.purpose is not None
        s.pending = Pending(
            question_id=e.question_id, candidate=e.candidate or "", purpose=s.purpose
        )
        s.confirm_phase, s.phase, s.awaiting = s.phase, "EVALUATE", "confirmation"
        return [_say("confirm_prompt", answer=e.candidate or "")]
    if s.phase == "EVALUATE":
        s.phase = s.confirm_phase or "QUESTION"
        s.confirm_phase = None
    s.pending = None
    if s.mode == "ASSESSMENT":
        s.test_results.append(
            TestResult(question_id=e.question_id, verdict=e.verdict, attempt_key=e.attempt_key)
        )
        s.test_index += 1
        return _next_test_question(s)
    if e.verdict != "correct":
        return _wrong_in_teaching(s, e.misconception_tag)
    effects = [_say("correct")]
    if s.purpose == "transfer":
        return [*effects, *_summary(s)]
    if s.purpose == "practice" or s.phase == "RECHECK":
        s.rechecks = 0
        return [*effects, *_reasoning(s)]
    return [*effects, *_next_diagnostic_or_reasoning(s)]


def _next(s: State) -> list[Effect]:
    if s.awaiting != "next":
        return [{"type": "rejected", "reason": "awaiting_answer"}]
    if s.phase == "GREETING":
        s.diag_index = 0
        if s.plan.diagnostic:
            return [_ask(s, s.plan.diagnostic[0], "diagnostic", "DIAGNOSTIC")]
        return _to_practice_or_reasoning(s)
    if s.phase == "REMEDIATE":
        assert s.question_id is not None and s.purpose is not None
        s.rechecks += 1
        return [_ask(s, s.question_id, s.purpose, "RECHECK")]
    if s.phase == "EXPLAIN":
        s.step_index += 1
        if s.step_index < len(s.plan.steps):
            return [_show(s, s.plan.steps[s.step_index], "EXPLAIN")]
        return _to_practice_or_reasoning(s)
    if s.phase == "SUMMARY":
        s.phase, s.awaiting = "ENDED", None
        return [{"type": "end", "reason": "completed"}, {"type": "checkpoint"}]
    return [{"type": "rejected", "reason": "nothing_to_advance"}]


def _hint(s: State) -> list[Effect]:
    if s.mode == "ASSESSMENT" or s.question_id is None or s.awaiting != "answer":
        return [{"type": "rejected", "reason": "no_hint_here"}]
    available = s.plan.hints.get(s.question_id, 0)
    if s.hint_level >= available:
        return [_say("no_more_hints")]
    s.hint_level += 1
    return [{"type": "hint", "question_id": s.question_id, "level": s.hint_level}]


def _replay(s: State) -> Effect:
    """Re-show the current block or question (repeat, resume)."""
    if s.awaiting in ("answer", "confirmation") and s.question_id:
        return {"type": "ask", "question_id": s.question_id, "purpose": s.purpose}
    if s.awaiting == "reasoning":
        return {"type": "ask_reasoning", "question_id": s.question_id}
    if s.block_id:
        return {"type": "show", "block_id": s.block_id}
    return _say("greeting")


# ---------------------------------------------------------------- transition


def transition(state: State, event: Event) -> tuple[State, list[Effect]]:
    s = state.model_copy(deep=True)
    effects: list[Effect]
    if s.phase == "ENDED" and not isinstance(event, SetLocale):
        return state, [{"type": "rejected", "reason": "ended"}]
    if s.phase == "PAUSED" and not isinstance(event, Resume | Stop | SetLocale | Repeat):
        return state, [{"type": "rejected", "reason": "paused"}]
    match event:
        case Start():
            if s.seq != 0:
                effects = [{"type": "rejected", "reason": "already_started"}]
            else:
                s.phase, s.awaiting = "GREETING", "next"
                effects = [_say("greeting")]
        case Next():
            effects = _next(s)
        case Graded():
            effects = _graded(s, event)
        case ConfirmNo():
            if s.awaiting != "confirmation" or s.pending is None:
                effects = [{"type": "rejected", "reason": "nothing_to_confirm"}]
            else:
                phase = s.confirm_phase or "QUESTION"
                s.confirm_phase = None
                effects = [_ask(s, s.pending.question_id, s.pending.purpose, phase)]
        case Hint():
            effects = _hint(s)
        case Repeat():
            effects = [_replay(s)]
        case Pause():
            s.resume_phase, s.resume_awaiting = s.phase, s.awaiting
            s.phase, s.awaiting = "PAUSED", None
            effects = [_say("paused"), {"type": "checkpoint"}]
        case Resume():
            if s.phase != "PAUSED":
                effects = [{"type": "rejected", "reason": "not_paused"}]
            else:
                s.phase, s.awaiting = s.resume_phase or "GREETING", s.resume_awaiting
                s.resume_phase = s.resume_awaiting = None
                effects = [_say("resumed"), _replay(s)]
        case Stop():
            if s.phase != "PAUSED":
                s.resume_phase, s.resume_awaiting = s.phase, s.awaiting
            s.phase, s.awaiting = "ENDED", None
            effects = [
                _say("stopped"),
                {"type": "summary"},
                {"type": "end", "reason": event.reason},
                {"type": "checkpoint"},
            ]
        case StartTest():
            if not s.plan.test:
                effects = [{"type": "rejected", "reason": "no_test"}]
            elif s.mode == "ASSESSMENT":
                effects = [_replay(s)]
            else:
                s.mode, s.test_index, s.test_results = "ASSESSMENT", 0, []
                s.pending = s.confirm_phase = None
                effects = [
                    {"type": "mode", "mode": "ASSESSMENT"},
                    _say("test_intro"),
                    *_next_test_question(s),
                ]
        case SetLocale():
            s.locale = event.locale
            effects = [{"type": "locale", "locale": event.locale}, _replay(s)]
    if effects and all(e["type"] == "rejected" for e in effects):
        return state, effects
    s.seq += 1
    return s, effects


def resume_from(state: State) -> State:
    """ENG-06: the state a new session starts from after a stop: the exact block and question."""
    s = state.model_copy(deep=True)
    s.phase = s.resume_phase or s.phase
    s.awaiting = s.resume_awaiting
    s.resume_phase = s.resume_awaiting = None
    if s.phase == "EVALUATE":  # an unconfirmed answer is asked again, never assumed
        s.phase = s.confirm_phase or ("ASSESS" if s.mode == "ASSESSMENT" else "QUESTION")
        s.awaiting, s.pending, s.confirm_phase = "answer", None, None
    return s
