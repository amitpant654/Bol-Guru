"""LANG-06 / OBS-03: the parser table in evals/parser/fractions.yaml plus each pack's test_set."""

from fractions import Fraction
from functools import cache
from pathlib import Path
from typing import Any

import pytest
import yaml

from app.config import settings
from app.content.loader import load_tree
from app.grading.numbers import Lexicon, intent, parse_answer, yes_no

EVALS = Path(__file__).resolve().parents[2] / "evals" / "parser" / "fractions.yaml"


@cache
def lexicon() -> Lexicon:
    return Lexicon.from_packs(load_tree(Path(settings.content_dir)).packs.values())


def table() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = yaml.safe_load(EVALS.read_text())["rows"]
    return rows


def pack_rows() -> list[dict[str, Any]]:
    packs = load_tree(Path(settings.content_dir)).packs.values()
    return [row for p in packs for row in p.get("test_set", [])]


def check(
    utterance: str, expected: str, raw: str | None = None, alts: list[str] | None = None
) -> None:
    got = parse_answer(utterance, lexicon())
    if expected in ("needs_confirmation", "none"):
        assert got.status == expected, got
        if alts is not None:
            assert list(got.alternatives) == alts, got
        return
    assert got.status == "value", got
    assert got.value == Fraction(expected), got
    if raw is not None:
        assert got.raw == raw, got


def test_table_is_big_enough() -> None:
    rows = table()
    assert len(rows) >= 60
    assert sum(r["expected"] == "needs_confirmation" for r in rows) >= 5


@pytest.mark.parametrize("row", table(), ids=lambda r: r["utterance"] or "<empty>")
def test_parser_table(row: dict[str, Any]) -> None:
    check(row["utterance"], row["expected"], row.get("raw"), row.get("alternatives"))


@pytest.mark.parametrize("row", pack_rows(), ids=lambda r: r["utterance"])
def test_pack_test_sets(row: dict[str, Any]) -> None:
    check(row["utterance"], row["expected"])


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("haan", "yes"),
        ("yes", "yes"),
        ("हाँ", "yes"),
        ("nahi", "no"),
        ("no", "no"),
        ("haan nahi", None),
        ("teen chauthai", None),
    ],
)
def test_yes_no(text: str, want: str | None) -> None:
    assert yes_no(text, lexicon()) == want


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("bas karo", "stop"),
        ("Bas karo!", "stop"),
        ("बस करो", "stop"),
        ("stop", "stop"),
        ("is chapter ka test lo", "test"),
        ("give me a hint", "hint"),
        ("phir se", "repeat"),
        ("three fourths", None),
    ],
)
def test_intents(text: str, want: str | None) -> None:
    assert intent(text, lexicon()) == want
