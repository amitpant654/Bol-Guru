"""The tutoring engine (ENG-01, ENG-02, ENG-06): a deterministic, pure state machine.

`transition(state, event) -> (state', effects)`. No I/O, no clock, no randomness. Grading
happens outside (app/tutor/service.py) and arrives here as a `Graded` event; effects tell
the caller what to show or say. The lesson plan (ordered item ids) is part of the state, so
a checkpoint resumes exactly even if content changes later.

Flow for one lesson (one objective), docs/decisions/0007-mastery-and-remediation.md:

    GREETING --next--> DIAGNOSTIC (diagnostic questions, in authored order)
      correct                 -> next diagnostic; after the last one: reasoning check
      incorrect + route_to    -> the lesson ends with a checkpoint at this question and a
                                 `route` effect: the prerequisite is taught first (gap routing)
      incorrect               -> REMEDIATE (misconception block if tagged, worked example)
      REMEDIATE --next-->        RECHECK (the same question again; never independent evidence)
      RECHECK correct         -> reasoning check ("Kaise nikala?"), once per lesson
      RECHECK incorrect       -> REMEDIATE again, at most MAX_RECHECKS times, then
                                 EXPLAIN (authored steps) --next--> QUESTION (practice)
    after reasoning           -> QUESTION practice with NEW items until independent_correct
                                 reaches the objective's min_correct_practice (a correct answer
                                 with no hints and not a recheck), then the transfer problem
    transfer answered         -> SUMMARY --next--> ENDED
    revision session          -> the planned revision items one by one, then SUMMARY (ENG-07)

    needs_confirmation        -> EVALUATE (awaiting yes/no); yes grades the candidate,
                                 no asks the same question again
    test (any time)           -> ASSESS in ASSESSMENT mode: the chapter test, one question
                                 at a time, no hints or remediation; then SUMMARY
    pause / stop              -> PAUSED / ENDED, remembering where to resume (ENG-06)

Mastery (ENG-04) is decided by app/tutor/mastery.py from persisted attempts, not here.
`ContentStep` moves the on-screen step highlight within the current block (UX-01/05).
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
Purpose = Literal[
    "diagnostic", "practice", "transfer", "assessment", "reasoning", "revision", "prediction"
]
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
    steps_count: dict[str, int] = {}  # block id -> highlightable steps (UX-01)
    min_correct: int = 1  # ENG-04 min_correct_practice of the objective
    revision: list[str] = []  # revision sessions only: the items to review (ENG-07)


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
    explanation_style: Literal["default", "hinglish"] = "default"
    explanation_only: bool = False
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
    kind: Literal["lesson", "revision"] = "lesson"
    content_step: int = 0  # highlighted step within block_id
    shown_blocks: list[str] = []  # CUR-05 completion: authored blocks shown
    independent_correct: int = 0  # ENG-04: seeded from earlier sessions by the service
    recheck: bool = False  # the open question is a recheck: never independent evidence
    reasoning_done: bool = False
    route_to: str | None = None  # gap routing: prerequisite objective to teach first
    return_lesson: str | None = None  # set by the service: lesson to go back to after a route
    doubt_return: dict[str, Any] | None = None  # where to go back to after a doubt's question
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
    route_to: str | None = None  # set by the service: gap to an unmastered prerequisite


class Doubt(BaseModel):
    """A child's question answered from served content (ADR-0008): show the block, and for
    Science ask a real-life prediction question, then return to where the child was."""

    type: Literal["doubt"] = "doubt"
    block_id: str
    follow_up_id: str | None = None


class ContentStep(BaseModel):
    type: Literal["content_step"] = "content_step"
    block_id: str
    step_index: int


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


class SetHinglish(BaseModel):
    type: Literal["set_hinglish"] = "set_hinglish"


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
    | SetLocale
    | SetHinglish
    | ContentStep
    | Doubt,
    Field(discriminator="type"),
]
Effect = dict[str, Any]


# ---------------------------------------------------------------- helpers


def _say(key: str, **params: str) -> Effect:
    return {"type": "say", "key": key, "params": params}


def _ask(
    s: State, question_id: str, purpose: Purpose, phase: Phase, recheck: bool = False
) -> Effect:
    s.phase, s.question_id, s.purpose = phase, question_id, purpose
    s.block_id, s.awaiting, s.hint_level, s.pending = question_id, "answer", 0, None
    s.content_step, s.recheck = 0, recheck
    return {"type": "ask", "question_id": question_id, "purpose": purpose}


def _seen(s: State, block_id: str) -> None:
    if block_id not in s.shown_blocks:
        s.shown_blocks.append(block_id)


def _show(s: State, block_id: str, phase: Phase) -> Effect:
    s.phase, s.block_id, s.awaiting, s.content_step = phase, block_id, "next", 0
    _seen(s, block_id)
    return {"type": "show", "block_id": block_id}


def _summary(s: State) -> list[Effect]:
    s.phase, s.awaiting, s.question_id, s.purpose, s.pending = "SUMMARY", "next", None, None, None
    s.mode = "TEACHING"
    return [_say("summary"), {"type": "mode", "mode": "TEACHING"}, {"type": "summary"}]


def _continue(s: State) -> list[Effect]:
    """After reasoning: new practice items until the threshold, then the transfer problem."""
    s.rechecks = 0
    if s.independent_correct < s.plan.min_correct and s.practice_index < len(s.plan.practice):
        return [_ask(s, s.plan.practice[s.practice_index], "practice", "QUESTION")]
    if s.plan.transfer:
        return [_say("transfer_intro"), _ask(s, s.plan.transfer[0], "transfer", "QUESTION")]
    return _summary(s)


def _reasoning(s: State) -> list[Effect]:
    if s.question_id is None or s.reasoning_done:
        return _continue(s)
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
    for shown in (block, s.plan.examples[0] if s.plan.examples else None):
        if shown:
            effects.append({"type": "show", "block_id": shown})
            _seen(s, shown)
    s.phase, s.awaiting, s.content_step = "REMEDIATE", "next", 0
    s.block_id = s.plan.examples[0] if s.plan.examples else block
    return effects


def _route(s: State, objective_id: str) -> list[Effect]:
    """Gap routing: end here with a checkpoint at this question; teach the prerequisite first."""
    s.route_to = objective_id
    s.resume_phase, s.resume_awaiting = s.phase, "answer"
    s.phase, s.awaiting = "ENDED", None
    return [
        _say("route_intro"),
        {"type": "route", "objective_id": objective_id},
        {"type": "end", "reason": "route"},
        {"type": "checkpoint"},
    ]


def _wrong(s: State, tag: str | None) -> Effect:
    """The correction line: the question's authored feedback for this tag when there is one
    (e.g. SCN-ENG-01 "For yesterday, say 'went'. Try again."), else the generic line."""
    if tag and s.question_id:
        return {"type": "feedback", "question_id": s.question_id, "tag": tag}
    return _say("incorrect")


def _wrong_in_teaching(s: State, tag: str | None, route_to: str | None) -> list[Effect]:
    if tag and tag not in s.tags_seen:
        s.tags_seen.append(tag)
    if s.purpose == "transfer":
        return [_wrong(s, tag), *_summary(s)]
    if route_to and s.purpose == "diagnostic" and not s.recheck:
        return [_wrong(s, tag), *_route(s, route_to)]
    if s.rechecks >= MAX_RECHECKS:
        # Remediation did not land: teach the authored steps (once), then practise.
        s.rechecks = 0
        if s.purpose == "practice":
            s.practice_index += 1
            return [_wrong(s, tag), *_to_practice_or_reasoning(s)]
        if s.plan.steps:
            s.step_index = 0
            return [_wrong(s, tag), _show(s, s.plan.steps[0], "EXPLAIN")]
        return _to_practice_or_reasoning(s)
    return [_wrong(s, tag), *_remediate(s, tag)]


def _to_practice_or_reasoning(s: State) -> list[Effect]:
    if s.practice_index < len(s.plan.practice):
        return [_ask(s, s.plan.practice[s.practice_index], "practice", "QUESTION")]
    return _reasoning(s)


def _next_revision(s: State) -> list[Effect]:
    if s.practice_index < len(s.plan.revision):
        return [_ask(s, s.plan.revision[s.practice_index], "revision", "QUESTION")]
    return _summary(s)


def _graded(s: State, e: Graded) -> list[Effect]:
    if e.question_id != s.question_id or s.awaiting not in ("answer", "reasoning", "confirmation"):
        return [{"type": "rejected", "reason": "not_awaiting_this_question"}]
    if s.purpose == "prediction" and s.doubt_return is not None:
        key = {"correct": "correct", "incorrect": "incorrect"}.get(
            e.verdict, "answer_saved_unchecked"
        )
        _restore(s)
        return [_say(key), _replay(s)]
    if s.awaiting == "reasoning":
        s.pending, s.reasoning_done = None, True
        key = "reasoning_ungraded" if e.verdict == "ungraded" else "reasoning_saved"
        return [_say(key), *_continue(s)]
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
    if s.purpose == "revision":
        s.test_results.append(
            TestResult(question_id=e.question_id, verdict=e.verdict, attempt_key=e.attempt_key)
        )
        s.practice_index += 1
        return [_say("correct" if e.verdict == "correct" else "incorrect"), *_next_revision(s)]
    if e.verdict == "ungraded":
        # No grader (ADR-0008): neutral. Saved, never remediated, never counted.
        effects = [_say("answer_saved_unchecked")]
        if s.purpose == "transfer":
            return [*effects, *_summary(s)]
        s.recheck = False
        if s.purpose == "practice":
            s.practice_index += 1
            return [*effects, *_reasoning(s)]
        return [*effects, *_next_diagnostic_or_reasoning(s)]
    if e.verdict != "correct":
        return _wrong_in_teaching(s, e.misconception_tag, e.route_to)
    effects = [_say("correct")]
    if s.purpose == "transfer":
        return [*effects, *_summary(s)]
    if s.recheck:
        s.rechecks, s.recheck = 0, False
        if s.purpose == "practice":
            s.practice_index += 1
        return [*effects, *_reasoning(s)]
    if s.purpose == "practice":
        if s.hint_level == 0:
            s.independent_correct += 1
        s.practice_index += 1
        return [*effects, *_reasoning(s)]
    return [*effects, *_next_diagnostic_or_reasoning(s)]


def _next(s: State) -> list[Effect]:
    if s.awaiting != "next":
        return [{"type": "rejected", "reason": "awaiting_answer"}]
    if s.explanation_only:
        blocks = [*s.plan.steps, *s.plan.examples]
        s.step_index += 1
        if s.step_index < len(blocks):
            return [_show(s, blocks[s.step_index], "EXPLAIN")]
        s.phase, s.awaiting = "ENDED", None
        return [{"type": "end", "reason": "completed"}, {"type": "checkpoint"}]
    if s.phase == "GREETING":
        s.diag_index = 0
        if s.kind == "revision":
            return _next_revision(s)
        if s.plan.diagnostic:
            return [_ask(s, s.plan.diagnostic[0], "diagnostic", "DIAGNOSTIC")]
        return _to_practice_or_reasoning(s)
    if s.phase == "REMEDIATE":
        assert s.question_id is not None and s.purpose is not None
        s.rechecks += 1
        return [_ask(s, s.question_id, s.purpose, "RECHECK", recheck=True)]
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
        return {"type": "show", "block_id": s.block_id, "step_index": s.content_step}
    return _say("greeting")


_RETURN_FIELDS = (
    "phase",
    "awaiting",
    "question_id",
    "block_id",
    "purpose",
    "content_step",
    "hint_level",
    "recheck",
)


def _restore(s: State) -> None:
    for k, v in (s.doubt_return or {}).items():
        setattr(s, k, v)
    s.doubt_return, s.pending = None, None


def _doubt(s: State, e: Doubt) -> list[Effect]:
    if s.awaiting == "confirmation" or s.mode == "ASSESSMENT":
        return [{"type": "rejected", "reason": "not_during_a_test_or_confirmation"}]
    effects: list[Effect] = [_say("doubt_answer_intro"), {"type": "show", "block_id": e.block_id}]
    _seen(s, e.block_id)
    if e.follow_up_id is None:
        return effects
    if s.doubt_return is None:  # a doubt during a doubt keeps the original return point
        s.doubt_return = {k: getattr(s, k) for k in _RETURN_FIELDS}
    return [*effects, _say("doubt_follow_up"), _ask(s, e.follow_up_id, "prediction", "QUESTION")]


def _content_step(s: State, e: ContentStep) -> list[Effect]:
    """UX-01/05: move the highlight within the current block. Unknown or out-of-range: rejected."""
    if e.block_id not in (s.block_id, s.question_id) or s.block_id is None:
        return [{"type": "rejected", "reason": "not_current_block"}]
    if not 0 <= e.step_index < s.plan.steps_count.get(e.block_id, 1):
        return [{"type": "rejected", "reason": "step_out_of_range"}]
    if e.step_index == s.content_step:
        return [{"type": "rejected", "reason": "already_there"}]
    s.content_step = e.step_index
    return [{"type": "step", "block_id": e.block_id, "step_index": e.step_index}]


# ---------------------------------------------------------------- transition


def transition(state: State, event: Event) -> tuple[State, list[Effect]]:
    s = state.model_copy(deep=True)
    effects: list[Effect]
    if s.explanation_only and not isinstance(
        event, Start | Next | Repeat | Pause | Resume | Stop | SetLocale | SetHinglish | ContentStep
    ):
        return state, [{"type": "rejected", "reason": "explanation_only"}]
    if s.phase == "ENDED" and not isinstance(event, SetLocale):
        return state, [{"type": "rejected", "reason": "ended"}]
    if s.phase == "PAUSED" and not isinstance(event, Resume | Stop | SetLocale | Repeat):
        return state, [{"type": "rejected", "reason": "paused"}]
    match event:
        case Start():
            if s.seq != 0:
                effects = [{"type": "rejected", "reason": "already_started"}]
            elif s.explanation_only and (blocks := [*s.plan.steps, *s.plan.examples]):
                effects = [_show(s, blocks[0], "EXPLAIN")]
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
        case SetHinglish():
            if s.mode == "ASSESSMENT":
                effects = [{"type": "rejected", "reason": "assessment"}]
            else:
                s.explanation_style = "hinglish"
                effects = [_replay(s)]
        case SetLocale():
            s.explanation_style = "default"
            s.locale = event.locale
            effects = [{"type": "locale", "locale": event.locale}, _replay(s)]
        case ContentStep():
            effects = _content_step(s, event)
        case Doubt():
            effects = _doubt(s, event)
    if effects and all(e["type"] == "rejected" for e in effects):
        return state, effects
    s.seq += 1
    return s, effects


def resume_from(state: State) -> State:
    """ENG-06: the state a new session starts from after a stop: the exact block and question."""
    s = state.model_copy(deep=True)
    s.phase = s.resume_phase or s.phase
    if s.resume_phase is not None:
        s.awaiting = s.resume_awaiting
    s.resume_phase = s.resume_awaiting = s.route_to = None
    if s.phase == "EVALUATE":  # an unconfirmed answer is asked again, never assumed
        s.phase = s.confirm_phase or ("ASSESS" if s.mode == "ASSESSMENT" else "QUESTION")
        s.awaiting, s.pending, s.confirm_phase = "answer", None, None
    return s
