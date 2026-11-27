"""OBS-03 / Phase 4: the English grader eval (evals/english/grader.yaml), deterministic tier.

Prints precision, recall and coverage per class for docs/metrics/phase-4.md (pytest -s). The
deterministic tier may abstain ("undecided"); abstentions count against recall, never as errors.
The rubric tier for those rows is measured by tests/test_live_english_eval.py (needs a key).
"""

from functools import cache
from pathlib import Path
from typing import Any

import yaml

from app.config import settings
from app.content.loader import load_tree
from app.grading.grade import grade_text
from app.grading.numbers import Lexicon

EVAL = Path(__file__).resolve().parents[2] / "evals" / "english" / "grader.yaml"
PREFIX = "english.c6.past."


@cache
def items() -> dict[str, dict[str, Any]]:
    tree = load_tree(Path(settings.content_dir))
    return {i["id"]: i for o in tree.objectives.values() for i in o.data["items"]}


def rows() -> list[dict[str, str]]:
    data: list[dict[str, str]] = yaml.safe_load(EVAL.read_text())["rows"]
    return data


def predict(row: dict[str, str]) -> tuple[str, str | None]:
    item = items()[PREFIX + row["q"]]
    g = grade_text(row["said"], item["structure"], item["locales"]["en-IN"], Lexicon())
    return g.outcome, g.misconception_tag


def scores() -> dict[str, Any]:
    out: dict[str, Any] = {}
    preds = [(r, *predict(r)) for r in rows()]
    for cls in ("correct", "incorrect"):
        tp = sum(1 for r, p, _ in preds if p == cls and r["truth"] == cls)
        fp = sum(1 for r, p, _ in preds if p == cls and r["truth"] != cls)
        truth = sum(1 for r in rows() if r["truth"] == cls)
        out[cls] = {
            "precision": tp / (tp + fp) if tp + fp else 1.0,
            "recall": tp / truth,
            "tp": tp,
            "fp": fp,
            "truth": truth,
        }
    tagged = [(r, t) for r, p, t in preds if p == "incorrect" and r.get("tag")]
    out["tag_accuracy"] = sum(1 for r, t in tagged if t == r["tag"]) / len(tagged)
    out["coverage"] = sum(1 for _, p, _ in preds if p != "undecided") / len(preds)
    out["n"] = len(preds)
    return out


def test_eval_is_big_enough_and_covers_every_english_tag() -> None:
    authored = {
        i["structure"]["tag"]
        for i in items().values()
        if i["kind"] == "misconception" and i["id"].startswith(PREFIX)
    }
    assert len(rows()) >= 40
    assert authored <= {r.get("tag") for r in rows()}


def test_deterministic_tier_never_passes_a_wrong_answer_or_fails_a_right_one() -> None:
    s = scores()
    print(f"english grader (deterministic tier): {s}")
    assert s["correct"]["precision"] == 1.0 and s["incorrect"]["precision"] == 1.0
    assert s["tag_accuracy"] == 1.0
    assert s["correct"]["recall"] == 1.0  # every authored right form is recognised


def test_undecided_rows_are_exactly_the_unlisted_wrong_forms() -> None:
    undecided = [r for r in rows() if predict(r)[0] == "undecided"]
    assert all(r["truth"] == "incorrect" and "tag" not in r for r in undecided)
