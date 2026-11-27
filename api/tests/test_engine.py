"""ENG-01/02/06: engine transitions, the SCN-MATH-01 and SCN-TEST-01 paths, and properties."""

from typing import Any

from hypothesis import given, settings
from hypothesis import strategies as st

from app.tutor.engine import (
    ConfirmNo,
    ContentStep,
    Doubt,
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
    steps_count={f"{OBJ}.example-1": 3},
    min_correct=2,
)
O1 = "math.c6.fractions.o1-equivalent"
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
    assert s.independent_correct == 0  # the recheck never counts (ADR-0007)
    # Reasoning (ungraded without a key) -> NEW practice items until min_correct (2)
    s, fx = run(s, Graded(question_id=f"{OBJ}.diag-1", verdict="ungraded"))
    assert {"type": "say", "key": "reasoning_ungraded", "params": {}} in fx
    assert (s.question_id, s.purpose, s.recheck) == (f"{OBJ}.practice-1", "practice", False)
    s, _ = run(s, Graded(question_id=f"{OBJ}.practice-1", verdict="correct"))
    assert (s.independent_correct, s.question_id) == (1, f"{OBJ}.practice-2")
    s, _ = run(s, Graded(question_id=f"{OBJ}.practice-2", verdict="correct"))
    assert s.independent_correct == 2
    assert (s.phase, s.question_id, s.purpose) == ("QUESTION", f"{OBJ}.transfer-1", "transfer")
    s, _ = run(s, Graded(question_id=f"{OBJ}.transfer-1", verdict="correct"), Next())
    assert s.phase == "ENDED"
    assert f"{OBJ}.misc-added-denominators" in s.shown_blocks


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


# ------------------------------------------------- Phase 3: ENG-04 flow, routing, steps


def at_practice(**over: Any) -> State:
    s, _ = run(
        new().model_copy(update=over),
        Start(),
        Next(),
        Graded(question_id=f"{OBJ}.diag-1", verdict="correct"),
        Graded(question_id=f"{OBJ}.diag-2", verdict="correct"),
        Graded(question_id=f"{OBJ}.diag-2", verdict="ungraded"),
    )
    return s


def test_hinted_practice_is_not_independent() -> None:
    s = at_practice()
    assert s.question_id == f"{OBJ}.practice-1"
    s, _ = run(s, Hint(), Graded(question_id=f"{OBJ}.practice-1", verdict="correct"))
    assert (s.independent_correct, s.question_id) == (0, f"{OBJ}.practice-2")
    s, _ = run(s, Graded(question_id=f"{OBJ}.practice-2", verdict="correct"))
    # Practice ran out before the threshold: on to transfer; mastery will say "needs practice".
    assert (s.independent_correct, s.purpose) == (1, "transfer")


def test_wrong_practice_rechecks_same_item_then_moves_to_a_new_one() -> None:
    s = at_practice()
    s, _ = run(s, Graded(question_id=f"{OBJ}.practice-1", verdict="incorrect"), Next())
    assert (s.phase, s.question_id, s.recheck) == ("RECHECK", f"{OBJ}.practice-1", True)
    s, _ = run(s, Graded(question_id=f"{OBJ}.practice-1", verdict="correct"))
    assert (s.independent_correct, s.question_id, s.recheck) == (0, f"{OBJ}.practice-2", False)


def test_threshold_met_earlier_skips_practice() -> None:
    s = at_practice(independent_correct=2)
    assert s.purpose == "transfer"


def test_gap_routes_to_prerequisite_with_checkpoint_at_the_question() -> None:
    s, _ = run(new(), Start(), Next())
    s, fx = run(
        s,
        Graded(
            question_id=f"{OBJ}.diag-1",
            verdict="incorrect",
            misconception_tag="numerators_not_scaled",
            route_to=O1,
        ),
    )
    assert s.phase == "ENDED" and s.route_to == O1
    assert {"type": "route", "objective_id": O1} in fx and "checkpoint" in types(fx)
    back = resume_from(s)
    assert (back.phase, back.question_id, back.awaiting, back.route_to) == (
        "DIAGNOSTIC",
        f"{OBJ}.diag-1",
        "answer",
        None,
    )


def test_no_routing_on_a_recheck() -> None:
    wrong = Graded(question_id=f"{OBJ}.diag-1", verdict="incorrect")
    s, _ = run(new(), Start(), Next(), wrong, Next())
    s, _ = run(s, Graded(question_id=f"{OBJ}.diag-1", verdict="incorrect", route_to=O1))
    assert s.phase == "REMEDIATE" and s.route_to is None


def test_content_step_highlight_rules() -> None:
    wrong = Graded(
        question_id=f"{OBJ}.diag-1", verdict="incorrect", misconception_tag="added_denominators"
    )
    s, _ = run(new(), Start(), Next(), wrong)
    assert (s.block_id, s.content_step) == (f"{OBJ}.example-1", 0)
    s2, fx = transition(s, ContentStep(block_id=f"{OBJ}.example-1", step_index=2))
    assert s2.content_step == 2
    assert fx == [{"type": "step", "block_id": f"{OBJ}.example-1", "step_index": 2}]
    for bad in (
        ContentStep(block_id=f"{OBJ}.example-1", step_index=3),
        ContentStep(block_id=f"{OBJ}.step-1", step_index=0),
        ContentStep(block_id=f"{OBJ}.example-1", step_index=-1),
        ContentStep(block_id=f"{OBJ}.example-1", step_index=2),
    ):
        after, fx = transition(s2, bad)
        assert after == s2 and types(fx) == ["rejected"]
    s3, _ = run(s2, Next())  # a new block (the recheck question) resets the highlight
    assert s3.content_step == 0


def test_revision_session_reviews_planned_items_then_summarises() -> None:
    plan = PLAN.model_copy(update={"revision": ["r1", "r2"]})
    s, _ = run(State(locale="en-IN", plan=plan, kind="revision"), Start(), Next())
    assert (s.question_id, s.purpose) == ("r1", "revision")
    s, _ = run(
        s,
        Graded(question_id="r1", verdict="incorrect", attempt_key="k1"),
        Graded(question_id="r2", verdict="correct", attempt_key="k2"),
    )
    assert s.phase == "SUMMARY"
    assert [(r.question_id, r.verdict) for r in s.test_results] == [
        ("r1", "incorrect"),
        ("r2", "correct"),
    ]


def test_ungraded_is_neutral_and_feedback_names_the_tag() -> None:
    s = at_practice()
    s, fx = run(s, Graded(question_id=f"{OBJ}.practice-1", verdict="ungraded"))
    assert {"type": "say", "key": "answer_saved_unchecked", "params": {}} in fx
    assert (s.independent_correct, s.question_id, s.phase) == (0, f"{OBJ}.practice-2", "QUESTION")
    s, fx = run(
        s,
        Graded(
            question_id=f"{OBJ}.practice-2",
            verdict="incorrect",
            misconception_tag="added_denominators",
        ),
    )
    assert fx[0] == {
        "type": "feedback",
        "question_id": f"{OBJ}.practice-2",
        "tag": "added_denominators",
    }


def test_doubt_shows_block_asks_prediction_then_returns() -> None:
    s, _ = run(new(), Start(), Next())  # at diag-1
    d, fx = run(s, Doubt(block_id=f"{OBJ}.step-1", follow_up_id=f"{OBJ}.transfer-1"))
    assert {"type": "show", "block_id": f"{OBJ}.step-1"} in fx
    assert (d.question_id, d.purpose, d.awaiting) == (f"{OBJ}.transfer-1", "prediction", "answer")
    back, fx = run(d, Graded(question_id=f"{OBJ}.transfer-1", verdict="ungraded"))
    assert (back.phase, back.question_id, back.purpose, back.doubt_return) == (
        s.phase,
        s.question_id,
        s.purpose,
        None,
    )
    assert fx[-1] == {"type": "ask", "question_id": f"{OBJ}.diag-1", "purpose": "diagnostic"}
    assert f"{OBJ}.step-1" in back.shown_blocks


def test_no_doubts_during_a_test() -> None:
    s, _ = run(new(), Start(), StartTest())
    after, fx = transition(s, Doubt(block_id=f"{OBJ}.step-1"))
    assert after == s and types(fx) == ["rejected"]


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
        route_to=st.sampled_from([None, None, O1]),
    ),
    st.builds(
        ContentStep,
        block_id=st.sampled_from([f"{OBJ}.example-1", f"{OBJ}.step-1", "other"]),
        step_index=st.integers(-1, 4),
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
        assert 0 <= s.content_step < max(1, PLAN.steps_count.get(s.block_id or "", 1))
        assert s.independent_correct <= len(PLAN.practice)
        if s.route_to is not None:
            assert s.phase == "ENDED" and s.resume_awaiting == "answer"
        # Pause then resume always lands where we were (ENG-06).
        if s.phase not in ("PAUSED", "ENDED"):
            back, _ = transition(transition(s, Pause())[0], Resume())
            assert (back.phase, back.question_id, back.block_id, back.awaiting) == (
                s.phase,
                s.question_id,
                s.block_id,
                s.awaiting,
            )
