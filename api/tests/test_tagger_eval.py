"""OBS-03 (Phase 3): the misconception tagger eval, evals/misconceptions/tagger.yaml.

Every row runs through the real deterministic grader (app/grading/grade.py) against the authored
question in content/. Per-tag accuracy is printed (pytest -s) for docs/metrics/phase-3.md.
"""

from collections import Counter
from functools import cache
from pathlib import Path
from typing import Any

import pytest
import yaml

from app.config import settings
from app.content.loader import load_tree
from app.grading.grade import grade_text
from app.grading.numbers import Lexicon

EVAL = Path(__file__).resolve().parents[2] / "evals" / "misconceptions" / "tagger.yaml"
PREFIX = "math.c6.fractions."


@cache
def content() -> tuple[Lexicon, dict[str, dict[str, Any]]]:
    tree = load_tree(Path(settings.content_dir))
    items = {i["id"]: i for o in tree.objectives.values() for i in o.data["items"]}
    return Lexicon.from_packs(tree.packs.values()), items


def rows() -> list[dict[str, str]]:
    data: list[dict[str, str]] = yaml.safe_load(EVAL.read_text())["rows"]
    return data


def label(q: str, said: str) -> str:
    lex, items = content()
    item = items[q if q.startswith("science.") else PREFIX + q]
    g = grade_text(said, item["structure"], item["locales"]["en-IN"], lex)
    if g.outcome == "correct":
        return "correct"
    if g.outcome == "incorrect":
        return g.misconception_tag or "untagged"
    return "confirm" if g.outcome == "needs_confirmation" else "ask_again"


def test_eval_covers_every_authored_tag() -> None:
    _, items = content()
    # Maths and Science tags; English tags are covered by evals/english/grader.yaml.
    authored = {
        i["structure"]["tag"]
        for i in items.values()
        if i["kind"] == "misconception" and i["id"].startswith((PREFIX, "science."))
    }
    assert authored <= {r["expected"] for r in rows()}
    assert len(rows()) >= 40


@pytest.mark.parametrize("row", rows(), ids=lambda r: f"{r['q']}:{r['said']}")
def test_tagger_row(row: dict[str, str]) -> None:
    assert label(row["q"], row["said"]) == row["expected"]


def test_report_accuracy_per_tag() -> None:
    total, right = Counter[str](), Counter[str]()
    for r in rows():
        total[r["expected"]] += 1
        right[r["expected"]] += label(r["q"], r["said"]) == r["expected"]
    for tag in sorted(total):
        print(f"tagger {tag}: {right[tag]}/{total[tag]}")
    print(f"tagger overall: {sum(right.values())}/{sum(total.values())}")
