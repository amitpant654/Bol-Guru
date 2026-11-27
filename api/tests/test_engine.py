"""ENG-01/02/06: engine transitions, the SCN-MATH-01 and SCN-TEST-01 paths, and properties."""

from typing import Any

from hypothesis import given, settings
from hypothesis import strategies as st

from app.tutor.engine import (
    ConfirmNo,
    Event,
    Graded,
    Hint,
    Next,
    Pause,
    Plan,
    Repeat,
    Resume,
    SetLocale,
    Start,
    StartTest,
    State,
    Stop,
    resume_from,
    transition,
)

OBJ = "math.c6.fractions.o3-add-unlike"
PLAN = Plan(
    diagnostic=[f"{OBJ}.diag-1", f"{OBJ}.diag-2"],
    steps=[f"{OBJ}.step-1", f"{OBJ}.step-2"],
    examples=[f"{OBJ}.example-1"],
    practice=[f"{OBJ}.practice-1", f"{OBJ}.practice-2"],
    transfer=[f"{OBJ}.transfer-1"],
    test=[f"t{i}" for i in range(1, 6)],
    misconceptions={"added_denominators": f"{OBJ}.misc-added-denominators"},
    hints={f"{OBJ}.practice-1": 3, f"{OBJ}.practice-2": 3},
)
VALID_PHASES = {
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
}


def new() -> State:
    return State(locale="en-IN", plan=PLAN)


def run(s: State, *events: Event) -> tuple[State, list[dict[str, Any]]]:
    effects: list[dict[str, Any]] = []
    for e in events:
        s, out = transition(s, e)
        effects += out
    return s, effects


def types(effects: list[dict[str, Any]]) -> list[str]:
    return [e["type"] for e in effects]


def test_scn_math_01_path() -> None:
    s, _ = run(new(), Start(), Next())
    assert (s.phase, s.question_id, s.purpose) == ("DIAGNOSTIC", f"{OBJ}.diag-1", "diagnostic")
    # "Two sixths" -> added_denominators -> misconception block + worked example
    s, fx = run(
        s,
        Graded(
            question_id=f"{OBJ}.diag-1", verdict="incorrect", misconception_tag="added_denominators"
        ),
    )
    assert s.phase == "REMEDIATE"
    shown = [e["block_id"] for e in fx if e["type"] == "show"]
    assert shown == [f"{OBJ}.misc-added-denominators", f"{OBJ}.example-1"]
    assert s.tags_seen == ["added_denominators"]
    # Recheck the same question; "Three-fourths" is correct -> "Kaise nikala?"
    s, _ = run(s, Next())
    assert (s.phase, s.question_id) == ("RECHECK", f"{OBJ}.diag-1")
    s, fx = run(s, Graded(question_id=f"{OBJ}.diag-1", verdict="correct"))
    assert s.awaiting == "reasoning" and "ask_reasoning" in types(fx)
    # Reasoning (ungraded without a key) -> transfer problem
    s, fx = run(s, Graded(question_id=f"{OBJ}.diag-1", verdict="ungraded"))
    assert {"type": "say", "key": "reasoning_ungraded", "params": {}} in fx
    assert (s.phase, s.question_id, s.purpose) == ("QUESTION", f"{OBJ}.transfer-1", "transfer")
    s, _ = run(s, Graded(question_id=f"{OBJ}.transfer-1", verdict="correct"), Next())
    assert s.phase == "ENDED"


def test_correct_diagnostics_go_to_reasoning_then_transfer() -> None:
    s, _ = run(new(), Start(), Next(), Graded(question_id=f"{OBJ}.diag-1", verdict="correct"))
    assert s.question_id == f"{OBJ}.diag-2"
    s, _ = run(s, Graded(question_id=f"{OBJ}.diag-2", verdict="correct"))
    assert s.awaiting == "reasoning"


def test_failed_rechecks_teach_steps_then_practice() -> None:
    wrong = Graded(question_id=f"{OBJ}.diag-1", verdict="incorrect")
    s, _ = run(new(), Start(), Next(), wrong, Next(), wrong, Next(), wrong)
    assert (s.phase, s.block_id) == ("EXPLAIN", f"{OBJ}.step-1")
    s, _ = run(s, Next(), Next())
    assert (s.phase, s.question_id, s.purpose) == ("QUESTION", f"{OBJ}.practice-1", "practice")


def test_hints_are_progressive_and_bounded() -> None:
    wrong = Graded(question_id=f"{OBJ}.diag-1", verdict="incorrect")
    s, _ = run(new(), Start(), Next(), wrong, Next(), wrong, Next(), wrong, Next(), Next())
    levels = []
    for _ in range(4):
        s, fx = run(s, Hint())
        levels += [e.get("level") for e in fx if e["type"] == "hint"]
    assert levels == [1, 2, 3]
    assert fx == [{"type": "say", "key": "no_more_hints", "params": {}}]


def test_confirmation_yes_and_no() -> None:
    s, _ = run(new(), Start(), Next())
    q = f"{OBJ}.diag-1"
    s, fx = run(s, Graded(question_id=q, verdict="needs_confirmation", candidate="7/4"))
    assert (s.phase, s.awaiting) == ("EVALUATE", "confirmation")
    assert fx[0]["params"] == {"answer": "7/4"}
    no, _ = run(s, ConfirmNo())
    assert (no.phase, no.awaiting, no.question_id) == ("DIAGNOSTIC", "answer", q)
    yes, _ = run(s, Graded(question_id=q, verdict="correct"))
    assert yes.question_id == f"{OBJ}.diag-2" and yes.pending is None


def test_scn_test_01_stop_at_q3_and_resume() -> None:
    s, fx = run(new(), Start(), StartTest())
    assert s.mode == "ASSESSMENT" and {"type": "mode", "mode": "ASSESSMENT"} in fx
    s, _ = run(
        s,
        Graded(question_id="t1", verdict="correct", attempt_key="a1"),
        Graded(question_id="t2", verdict="incorrect", attempt_key="a2"),
    )
    assert s.question_id == "t3"
    s, fx = run(s, Hint())
    assert types(fx) == ["rejected"]  # no hints in a test
    stopped, fx = run(s, Stop())
    assert stopped.phase == "ENDED" and "checkpoint" in types(fx)
    resumed = resume_from(stopped)
    assert (resumed.phase, resumed.question_id, resumed.test_index) == ("ASSESS", "t3", 2)
    assert [r.question_id for r in resumed.test_results] == ["t1", "t2"]
    s, _ = run(resumed, *[Graded(question_id=f"t{i}", verdict="correct") for i in (3, 4, 5)])
    assert s.phase == "SUMMARY" and s.mode == "TEACHING" and len(s.test_results) == 5


def test_test_confirmation_resumes_unconfirmed_as_question() -> None:
    s, _ = run(
        new(),
        Start(),
        StartTest(),
        Graded(question_id="t1", verdict="needs_confirmation", candidate="paune"),
    )
    s, _ = run(s, Stop())
    r = resume_from(s)
    assert (r.phase, r.awaiting, r.question_id, r.pending) == ("ASSESS", "answer", "t1", None)


def test_pause_resume_restores_exact_position() -> None:
    s, _ = run(new(), Start(), Next())
    p, fx = run(s, Pause())
    assert p.phase == "PAUSED" and "checkpoint" in types(fx)
    _, fx = run(p, Graded(question_id=f"{OBJ}.diag-1", verdict="correct"))
    assert types(fx) == ["rejected"]
    r, fx = run(p, Resume())
    assert (r.phase, r.question_id, r.awaiting) == (s.phase, s.question_id, s.awaiting)
    assert fx[-1] == {"type": "ask", "question_id": f"{OBJ}.diag-1", "purpose": "diagnostic"}


def test_wrong_question_is_rejected_and_state_unchanged() -> None:
    s, _ = run(new(), Start(), Next())
    after, fx = transition(s, Graded(question_id="other", verdict="correct"))
    assert after == s and types(fx) == ["rejected"]


def test_set_locale_keeps_position() -> None:
    s, _ = run(new(), Start(), Next())
    t, fx = run(s, SetLocale(locale="hi-IN"))
    assert t.locale == "hi-IN" and t.question_id == s.question_id
    assert fx[-1]["type"] == "ask"


# ---------------------------------------------------------------- properties

QUESTIONS = [*PLAN.diagnostic, *PLAN.practice, *PLAN.transfer, *PLAN.test, "other"]
events = st.one_of(
    st.just(Next()),
    st.just(Hint()),
    st.just(Repeat()),
    st.just(Pause()),
    st.just(Resume()),
    st.just(Stop()),
    st.just(StartTest()),
    st.just(ConfirmNo()),
    st.just(Start()),
    st.builds(
        Graded,
        question_id=st.sampled_from(QUESTIONS),
        verdict=st.sampled_from(["correct", "incorrect", "needs_confirmation", "ungraded"]),
        misconception_tag=st.sampled_from([None, "added_denominators", "unknown"]),
        candidate=st.just("3/4"),
    ),
)


@settings(max_examples=300, deadline=None)
@given(st.lists(events, max_size=40))
def test_random_sequences_stay_valid(seq: list[Event]) -> None:
    s = new()
    for e in seq:
        before = s
        s, fx = transition(s, e)
        assert s.phase in VALID_PHASES
        assert s.seq >= before.seq
        if all(f["type"] == "rejected" for f in fx):
            assert s == before  # rejected events never change state
        if s.awaiting in ("answer", "reasoning", "confirmation"):
            assert s.question_id is not None
        if s.awaiting == "confirmation":
            assert s.pending is not None and s.phase == "EVALUATE"
        if s.mode == "ASSESSMENT" and s.awaiting == "answer":
            assert s.question_id in PLAN.test
        # Pause then resume always lands where we were (ENG-06).
        if s.phase not in ("PAUSED", "ENDED"):
            back, _ = transition(transition(s, Pause())[0], Resume())
            assert (back.phase, back.question_id, back.block_id, back.awaiting) == (
                s.phase,
                s.question_id,
                s.block_id,
                s.awaiting,
            )
