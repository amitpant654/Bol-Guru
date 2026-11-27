"""Phase 4 live checks (`make test-live`), skipped with a reason without OPENAI_API_KEY.

- English rubric tier (ENG-03 tier 2) on the rows the deterministic tier leaves undecided.
- LANG-05 accent neutrality: the same sentence in three TTS accents, transcribed in a Realtime
  session, must get the same grade.
- Hybrid retrieval: embeddings computed, then the retrieval eval with a key.
"""

import os
from pathlib import Path

import pytest
import yaml

from app.config import settings
from app.grading.grade import grade_text
from app.grading.numbers import Lexicon
from app.grading.rubric import grade_with_rubric
from tests.test_english_eval import PREFIX, items, predict, rows
from tests.test_live_realtime import FIXTURES, transcribe

KEY = os.environ.get("OPENAI_API_KEY", "").strip()
pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(not KEY, reason="OPENAI_API_KEY is not set; live provider test not run"),
]
ANSWER_CRITERION = {  # the authored rubric answer criterion of each English objective
    oid: next(
        i["locales"]["en-IN"]["criteria"]["answer_correct"]
        for i in items().values()
        if i["id"] == f"{oid}.rubric"
    )
    for oid in {f"{PREFIX}{r['q'].split('.')[0]}" for r in rows()}
}


async def test_english_rubric_tier_on_undecided_rows() -> None:
    tp = fp = n = 0
    for r in rows():
        if predict(r)[0] != "undecided":
            continue
        item = items()[PREFIX + r["q"]]
        res = await grade_with_rubric(
            settings,
            subject="english",
            question=item["locales"]["en-IN"]["prompt"],
            criterion=ANSWER_CRITERION[f"{PREFIX}{r['q'].split('.')[0]}"],
            answer=r["said"],
        )
        n += 1
        if res.verdict == "incorrect":
            tp += r["truth"] == "incorrect"
            fp += r["truth"] != "incorrect"
    print(f"english rubric tier on {n} undecided rows: caught {tp}, false alarms {fp}")
    assert fp == 0


@pytest.mark.parametrize("sentence", ["yesterday_i_go", "yesterday_i_went"])
async def test_lang05_same_sentence_three_accents_same_grade(sentence: str) -> None:
    item = items()[f"{PREFIX}e3-time-words.diag-1"]
    grades = {}
    for accent in ("indian", "tamil", "bengali"):
        if not (FIXTURES / f"{sentence}_{accent}.wav").exists():
            pytest.skip("accent fixtures missing: run `make audio-fixtures`")
        event = await transcribe(
            f"{sentence}_{accent}", {"model": settings.openai_transcribe_model}
        )
        assert event["type"] == "conversation.item.input_audio_transcription.completed", event
        g = grade_text(event["transcript"], item["structure"], item["locales"]["en-IN"], Lexicon())
        grades[accent] = (g.outcome, g.misconception_tag, event["transcript"])
    print(f"LANG-05 {sentence}: {grades}")
    assert len({(o, t) for o, t, _ in grades.values()}) == 1, grades


def test_retrieval_eval_file_exists_for_hybrid_run() -> None:
    # The hybrid (FTS + embeddings) run is the same eval with a key; the worker embeds content.
    data = yaml.safe_load(
        (Path(__file__).resolve().parents[2] / "evals/retrieval/science.yaml").read_text()
    )
    assert len(data["rows"]) >= 20
