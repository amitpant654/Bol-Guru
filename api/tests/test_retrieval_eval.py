"""OBS-03 / Phase 4: the doubt retrieval eval (evals/retrieval/science.yaml), FTS (keyless).

Prints hit rate (in scope -> the expected objective's block) and false-match rate (out of scope
-> any block) for docs/metrics/phase-4.md. Thresholds live in app/tutor/retrieval.py.
"""

import uuid
from pathlib import Path
from typing import Any

import yaml
from pydantic import SecretStr

from app.config import settings
from app.deps import SessionLocal
from app.models import Student
from app.tutor import retrieval
from app.tutor.service import packs
from tests.conftest import NewClient, add_child, signup_guardian

EVAL = Path(__file__).resolve().parents[2] / "evals" / "retrieval" / "science.yaml"
KEYLESS = settings.model_copy(update={"openai_api_key": SecretStr("")})


def rows() -> list[dict[str, str]]:
    data: list[dict[str, str]] = yaml.safe_load(EVAL.read_text())["rows"]
    return data


async def run_eval(new_client: NewClient) -> dict[str, Any]:
    c = await new_client()
    await signup_guardian(c)
    child = await add_child(c, subjects=["mathematics", "english", "science"])
    results = []
    async with SessionLocal() as db:
        student = await db.get(Student, uuid.UUID(child))
        assert student is not None
        all_packs = await packs(db)
        for r in rows():
            stop = set((all_packs[r["locale"]].get("phrases") or {}).get("stopwords", []))
            match, _ = await retrieval.find(db, KEYLESS, student, r["locale"], r["ask"], stop)
            results.append((r, match))
    inscope = [(r, m) for r, m in results if r["expect"] != "none"]
    outscope = [(r, m) for r, m in results if r["expect"] == "none"]
    return {
        "hit_rate": sum(1 for r, m in inscope if m and m.objective_id == r["expect"])
        / len(inscope),
        "wrong_block": sum(1 for r, m in inscope if m and m.objective_id != r["expect"]),
        "missed": [r["ask"] for r, m in inscope if m is None],
        "false_match_rate": sum(1 for _, m in outscope if m) / len(outscope),
        "false_matches": [r["ask"] for r, m in outscope if m],
        "n_in": len(inscope),
        "n_out": len(outscope),
    }


async def test_retrieval_eval(new_client: NewClient) -> None:
    s = await run_eval(new_client)
    print(f"retrieval (FTS, keyless): {s}")
    assert s["false_match_rate"] == 0.0  # never answer an out-of-scope question from content
    assert s["wrong_block"] == 0
    assert s["hit_rate"] >= 0.75
