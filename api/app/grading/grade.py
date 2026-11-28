"""ENG-03 tier 1: deterministic grading of an answer against an item's authored structure.

The answer key lives in `content_items.structure` and never leaves the server.
"""

import re
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Any, Literal

from app.grading.numbers import Lexicon, Parsed, normalize, option_number, parse_answer, yes_no

Outcome = Literal[
    "correct", "incorrect", "needs_confirmation", "ask_again", "unsupported", "undecided"
]
_WORDS = re.compile(r"[a-z]+(?:'[a-z]+)?")


@dataclass(frozen=True)
class Grade:
    outcome: Outcome
    misconception_tag: str | None = None
    candidate: str | None = None  # the single reading to confirm, for needs_confirmation
    parsed: dict[str, Any] = field(default_factory=dict)


def _matches_key(value: Fraction, raw: str | None, answer: dict[str, Any]) -> bool:
    key = Fraction(str(answer["value"]))
    if value != key:
        return False
    if answer.get("accept_equivalent", True):
        return True
    # Simplest (or exact authored) form was asked for: the unreduced form must match it.
    return raw in (str(answer["value"]), f"{value.numerator}/{value.denominator}")


def grade_value(value: Fraction, raw: str | None, structure: dict[str, Any]) -> Grade:
    answer = structure["answer"]
    parsed = {"value": str(value), "raw": raw}
    if _matches_key(value, raw, answer):
        return Grade("correct", parsed=parsed)
    for m in structure.get("misconceptions", []):
        if raw is not None and raw == str(m["answer"]):
            return Grade("incorrect", m["tag"], parsed=parsed)
    return Grade("incorrect", parsed=parsed)


def _grade_mcq(text: str, structure: dict[str, Any], body: dict[str, Any], lex: Lexicon) -> Grade:
    keys = [str(o) for o in structure.get("options", [])]
    chosen: str | None = None
    if sorted(keys) == ["no", "yes"]:
        chosen = yes_no(text, lex)
    else:
        said = " ".join(normalize(text))
        labels = [str(o) for o in body.get("options", [])]
        for i, key in enumerate(keys):
            names = {" ".join(normalize(key)), str(i + 1)}
            if i < len(labels):
                names.add(" ".join(normalize(labels[i])))
            if said in names:
                chosen = key
        n = option_number(text, lex) if chosen is None else None
        if n is not None and 1 <= n <= len(keys):
            chosen = keys[n - 1]  # "pehla wala", "the second one" (LANG-01)
    if chosen is None:
        return Grade("ask_again")
    parsed = {"option": chosen}
    if chosen == str(structure["answer"]["value"]):
        return Grade("correct", parsed=parsed)
    for m in structure.get("misconceptions", []):
        if chosen == str(m["answer"]):
            return Grade("incorrect", m["tag"], parsed=parsed)
    return Grade("incorrect", parsed=parsed)


def _words(text: str) -> list[str]:
    return _WORDS.findall(text.lower().replace("’", "'"))


def _has(words: list[str], phrase: str) -> bool:
    target = _words(phrase)
    n = len(target)
    return n > 0 and any(words[i : i + n] == target for i in range(len(words) - n + 1))


def _grade_form(text: str, structure: dict[str, Any]) -> Grade:
    """ENG-03 tier 1 for English (ADR-0008): the target word form must appear and no authored
    error form. Only the words matter: never accent or pronunciation (LANG-05)."""
    words = _words(text)
    parsed: dict[str, Any] = {"words": len(words)}
    errors = sorted(structure.get("misconceptions", []), key=lambda m: -len(_words(m["answer"])))
    for m in errors:  # longest first: "did went" before "went"
        if _has(words, str(m["answer"])):
            return Grade("incorrect", m["tag"], parsed={**parsed, "matched": m["answer"]})
    if _has(words, str(structure["answer"]["value"])):
        return Grade("correct", parsed={**parsed, "matched": structure["answer"]["value"]})
    return Grade("undecided", parsed=parsed)  # tier 2 (rubric grader) decides, or ask again


def grade_text(text: str, structure: dict[str, Any], body: dict[str, Any], lex: Lexicon) -> Grade:
    kind = structure["answer"]["type"]
    if kind == "mcq":
        return _grade_mcq(text, structure, body, lex)
    if kind == "form":
        return _grade_form(text, structure)
    if kind not in ("fraction", "integer"):
        return Grade("unsupported")
    p: Parsed = parse_answer(text, lex)
    if p.status == "none":
        return Grade("ask_again", parsed=p.as_json())
    if p.status == "needs_confirmation":
        if len(p.alternatives) == 1:
            return Grade("needs_confirmation", candidate=p.alternatives[0], parsed=p.as_json())
        return Grade("ask_again", parsed=p.as_json())
    assert p.value is not None
    g = grade_value(p.value, p.raw, structure)
    return Grade(g.outcome, g.misconception_tag, parsed=p.as_json())


def grade_candidate(candidate: str, structure: dict[str, Any]) -> Grade:
    """Grade a reading the child has confirmed ("yes, 9/11")."""
    if structure["answer"]["type"] == "mcq":
        key = str(structure["answer"]["value"])
        tag = next(
            (
                m["tag"]
                for m in structure.get("misconceptions", [])
                if str(m["answer"]) == candidate
            ),
            None,
        )
        return Grade(
            "correct" if candidate == key else "incorrect", tag, parsed={"option": candidate}
        )
    return grade_value(Fraction(candidate), candidate, structure)
