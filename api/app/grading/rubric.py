"""ENG-03 tier 2: a server-side rubric grader for free-text reasoning ("Kaise nikala?").

It calls the Responses API with a JSON-schema structured output (docs/research/openai-realtime.md
§I) using OPENAI_GRADER_MODEL. It is never the realtime model's own judgement. Without a key,
or on any provider error, the answer is stored as `ungraded` with the reason; no grade is invented.
"""

import json
import logging
from dataclasses import dataclass, field
from typing import Any, Literal

import httpx

from app.config import Settings

log = logging.getLogger("app.grading.rubric")
CONFIDENT = 0.7
TIMEOUT_S = 15.0
NO_KEY = "rubric grader disabled: OPENAI_API_KEY not set"

INSTRUCTIONS = (
    "You check a school child's explanation of how they solved a maths problem against ONE "
    "rubric criterion. Judge the mathematical idea only. The explanation may be in English, "
    "Hindi or Hinglish, may come from speech recognition, and may have grammar or spelling "
    "mistakes: never penalise language, accent or grammar. Return JSON only."
)
SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["criterion_met", "confidence", "evidence"],
    "properties": {
        "criterion_met": {"type": "boolean"},
        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
        "evidence": {"type": "string", "description": "Short quote or paraphrase, max 200 chars"},
    },
}


@dataclass(frozen=True)
class RubricResult:
    verdict: Literal["correct", "incorrect", "needs_confirmation", "ungraded"]
    grader: Literal["rubric_model", "none"]
    model: str | None = None
    confidence: float | None = None
    evidence: dict[str, Any] = field(default_factory=dict)


def _output_text(body: dict[str, Any]) -> str:
    for item in body.get("output", []):
        if item.get("type") == "message":
            for part in item.get("content", []):
                if part.get("type") == "output_text":
                    return str(part["text"])
    raise ValueError("no output_text in response")


async def grade_reasoning(
    cfg: Settings,
    *,
    question: str,
    criterion: str,
    explanation: str,
    transport: httpx.AsyncBaseTransport | None = None,
) -> RubricResult:
    if not cfg.openai_key:
        return RubricResult("ungraded", "none", evidence={"reason": NO_KEY})
    payload = {
        "model": cfg.openai_grader_model,
        "instructions": INSTRUCTIONS,
        "input": json.dumps(
            {"problem": question, "criterion": criterion, "child_explanation": explanation[:1000]},
            ensure_ascii=False,
        ),
        "reasoning": {"effort": "none"},
        "text": {
            "format": {
                "type": "json_schema",
                "name": "rubric_check",
                "schema": SCHEMA,
                "strict": True,
            }
        },
    }
    try:
        async with httpx.AsyncClient(transport=transport, timeout=TIMEOUT_S) as client:
            r = await client.post(
                f"{cfg.openai_base_url.rstrip('/')}/responses",
                json=payload,
                headers={"Authorization": f"Bearer {cfg.openai_key}"},
            )
        r.raise_for_status()
        out = json.loads(_output_text(r.json()))
        met, confidence = bool(out["criterion_met"]), float(out["confidence"])
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        log.warning("rubric grader failed", extra={"error": type(exc).__name__})
        return RubricResult(
            "ungraded", "none", evidence={"reason": f"rubric grader error: {type(exc).__name__}"}
        )
    verdict: Literal["correct", "incorrect", "needs_confirmation"]
    if confidence < CONFIDENT:
        verdict = "needs_confirmation"  # ENG-03 (3): low confidence is never a pass or fail
    else:
        verdict = "correct" if met else "incorrect"
    evidence = {"criterion_met": met, "model_evidence": str(out.get("evidence", ""))[:200]}
    return RubricResult(verdict, "rubric_model", cfg.openai_grader_model, confidence, evidence)
