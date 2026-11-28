"""OBS-03 (Phase 7): Hinglish code-switch eval, evals/hinglish/code_switch.yaml, run through the
real deterministic functions with the real language packs. Prints accuracy per kind (pytest -s)
for docs/metrics/phase-7.md, and fails if overall accuracy drops below the recorded baseline."""

from collections import Counter
from pathlib import Path
from typing import Any

import yaml

from app.config import settings
from app.content.loader import load_tree
from app.grading import numbers as n

EVAL = Path("/evals/hinglish/code_switch.yaml")
BASELINE = 0.95  # recorded 2026-11-28 (docs/metrics/phase-7.md); a regression guard, not a goal


def predict(kind: str, text: str, lex: n.Lexicon) -> Any:
    if kind == "number":
        p = n.parse_answer(text, lex)
        return str(p.value) if p.status == "value" else p.status
    if kind == "intent":
        return n.intent(text, lex) or "none"
    if kind == "language":
        return n.language_request(text, lex) or "none"
    if kind == "option":
        return n.option_number(text, lex) or "none"
    if kind == "yes_no":
        return n.yes_no(text, lex) or "none"
    return n.strict_yes(text, lex)


def test_hinglish_code_switch_eval() -> None:
    lex = n.Lexicon.from_packs(load_tree(Path(settings.content_dir)).packs.values())
    rows = yaml.safe_load(EVAL.read_text())["rows"]
    total: Counter[str] = Counter()
    right: Counter[str] = Counter()
    misses = []
    for row in rows:
        got = predict(row["kind"], row["utterance"], lex)
        want = row["expected"]
        ok = got == want or str(got) == str(want)
        total[row["kind"]] += 1
        right[row["kind"]] += ok
        if not ok:
            misses.append(f"{row['kind']}: {row['utterance']!r} -> {got!r} (expected {want!r})")
    for kind in total:
        print(f"hinglish {kind}: {right[kind]}/{total[kind]}")
    accuracy = sum(right.values()) / sum(total.values())
    print(f"hinglish overall: {sum(right.values())}/{sum(total.values())} = {accuracy:.0%}")
    print("misses:", *misses, sep="\n  ")
    assert accuracy >= BASELINE, misses
