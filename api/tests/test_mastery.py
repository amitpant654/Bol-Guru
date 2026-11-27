"""ENG-04: the mastery rule's edge cases (pure function over attempt evidence)."""

from app.tutor.mastery import Evidence, rule

CFG = {"min_correct_practice": 2, "require_reasoning": True, "require_transfer_without_hints": True}
n = 0


def a(
    purpose: str,
    verdict: str = "correct",
    *,
    q: str | None = None,
    grader: str = "deterministic",
    hints: int = 0,
    independent: bool | None = None,
) -> Evidence:
    global n
    n += 1
    if independent is None:
        independent = purpose == "practice" and hints == 0
    return Evidence(f"a{n}", q or f"q{n}", purpose, verdict, grader, hints, independent)


GOOD = [a("practice"), a("practice"), a("reasoning", grader="rubric_model"), a("transfer")]


def test_all_three_criteria_give_mastery_with_evidence() -> None:
    r = rule("o", CFG, GOOD)
    assert r.mastered and (r.reasoning, r.transfer) == ("met", "met")
    assert len(r.evidence["practice"]) == 2 and r.evidence["reasoning"] and r.evidence["transfer"]


def test_reasoning_without_a_grader_is_not_checked_never_assumed() -> None:
    attempts = [*GOOD[:2], a("reasoning", "ungraded", grader="none"), a("transfer")]
    r = rule("o", CFG, attempts)
    assert not r.mastered and r.reasoning == "not_checked"


def test_reasoning_judged_wrong_is_not_met() -> None:
    attempts = [*GOOD[:2], a("reasoning", "incorrect", grader="rubric_model"), a("transfer")]
    assert rule("o", CFG, attempts).reasoning == "not_met"


def test_low_confidence_reasoning_does_not_count() -> None:
    attempts = [
        *GOOD[:2],
        a("reasoning", "needs_confirmation", grader="rubric_model"),
        a("transfer"),
    ]
    r = rule("o", CFG, attempts)
    assert not r.mastered and r.reasoning == "not_checked"


def test_hints_on_transfer_block_mastery() -> None:
    attempts = [*GOOD[:3], a("transfer", hints=1)]
    r = rule("o", CFG, attempts)
    assert not r.mastered and r.transfer == "not_met"


def test_same_question_counts_once() -> None:
    attempts = [a("practice", q="p1"), a("practice", q="p1"), *GOOD[2:]]
    r = rule("o", CFG, attempts)
    assert not r.mastered and r.practice_correct == 1


def test_hinted_or_recheck_practice_does_not_count() -> None:
    attempts = [a("practice", hints=2), a("practice", independent=False), a("practice"), *GOOD[2:]]
    r = rule("o", CFG, attempts)
    assert (r.mastered, r.practice_correct) == (False, 1)


def test_wrong_practice_does_not_count() -> None:
    assert rule("o", CFG, [a("practice", "incorrect"), *GOOD[1:]]).practice_correct == 1


def test_thresholds_come_from_the_objective() -> None:
    lenient = {
        "min_correct_practice": 1,
        "require_reasoning": False,
        "require_transfer_without_hints": False,
    }
    r = rule("o", lenient, [a("practice")])
    assert r.mastered and (r.reasoning, r.transfer) == ("not_required", "not_required")
    assert not rule("o", {**CFG, "min_correct_practice": 3}, GOOD).mastered


def test_no_evidence_no_mastery() -> None:
    r = rule("o", CFG, [])
    assert (r.mastered, r.practice_correct, r.reasoning, r.transfer) == (
        False,
        0,
        "not_checked",
        "not_met",
    )
