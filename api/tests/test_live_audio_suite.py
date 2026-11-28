"""Phase 5 audio suite (`make test-live` after `make audio-fixtures audio-mix`): each task clip
under each noise condition is transcribed in a Realtime session and graded; task success rate
per condition goes to docs/metrics/phase-5.md. Skipped with a reason without a key."""

import os
from collections import defaultdict
from functools import cache
from pathlib import Path
from typing import Any

import pytest

from app.config import settings
from app.content.loader import load_tree
from app.grading.grade import grade_text
from app.grading.numbers import Lexicon, intent
from tests.test_live_realtime import FIXTURES, transcribe

KEY = os.environ.get("OPENAI_API_KEY", "").strip()
pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(not KEY, reason="OPENAI_API_KEY is not set; live provider test not run"),
]
# clip -> (question id or None for an intent, expected outcome, expected tag)
TASKS: dict[str, tuple[str | None, str, str | None]] = {
    "two_sixths": ("math.c6.fractions.o3-add-unlike.diag-1", "incorrect", "added_denominators"),
    "three_fourths": ("math.c6.fractions.o3-add-unlike.diag-1", "correct", None),
    "nau_gyarah": ("math.c6.fractions.o2-add-like.assess-1", "needs_confirmation", None),
    "yesterday_i_go": ("english.c6.past.e3-time-words.diag-1", "incorrect", "present_for_past"),
    "yesterday_i_went": ("english.c6.past.e3-time-words.diag-1", "correct", None),
    "aadha": ("math.c6.fractions.o2-add-like.assess-2", "correct", None),
    "five_sixths": ("math.c6.fractions.o3-add-unlike.assess-1", "correct", None),
    "bas_karo": (None, "stop", None),
}


@cache
def content() -> tuple[Lexicon, dict[str, dict[str, Any]]]:
    tree = load_tree(Path(settings.content_dir))
    return (
        Lexicon.from_packs(tree.packs.values()),
        {i["id"]: i for o in tree.objectives.values() for i in o.data["items"]},
    )


def succeeded(clip: str, transcript: str) -> bool:
    lex, items = content()
    qid, outcome, tag = TASKS[clip]
    if qid is None:
        return intent(transcript, lex) == outcome
    item = items[qid]
    g = grade_text(transcript, item["structure"], item["locales"]["en-IN"], lex)
    return (g.outcome, g.misconception_tag) == (outcome, tag)


async def test_task_success_rate_per_condition() -> None:
    mixed = FIXTURES / "mixed"
    if not (mixed / "manifest.yaml").exists():
        pytest.skip("mixed fixtures missing: run `make audio-fixtures audio-mix`")
    results: dict[str, list[bool]] = defaultdict(list)
    for wav in sorted(mixed.glob("*__*.wav")):
        clip, cond = wav.stem.split("__")
        event = await transcribe(f"mixed/{wav.stem}", {"model": settings.openai_transcribe_model})
        ok = event["type"].endswith(".completed") and succeeded(clip, event.get("transcript", ""))
        results[cond].append(ok)
    for cond, oks in sorted(results.items()):
        print(f"audio suite {cond}: {sum(oks)}/{len(oks)} = {sum(oks) / len(oks):.0%}")
    assert sum(results["clean"]) == len(results["clean"])  # clean speech must always succeed
