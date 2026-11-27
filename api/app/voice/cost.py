"""OBS-01/02: usage from provider events, priced from config/pricing.yaml (never hardcoded)."""

from functools import cache
from pathlib import Path
from typing import Any

import yaml

PER = 1_000_000


@cache
def pricing(path: str) -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load(Path(path).read_text())
    return data


def add_response_usage(total: dict[str, int], usage: dict[str, Any]) -> None:
    """Accumulate response.done -> response.usage (research §C field names)."""
    inp = usage.get("input_token_details") or {}
    cached = inp.get("cached_tokens_details") or {}
    out = usage.get("output_token_details") or {}
    for key, value in (
        ("input_audio", inp.get("audio_tokens")),
        ("input_text", inp.get("text_tokens")),
        ("cached_audio", cached.get("audio_tokens")),
        ("cached_text", cached.get("text_tokens")),
        ("output_audio", out.get("audio_tokens")),
        ("output_text", out.get("text_tokens")),
    ):
        total[key] = total.get(key, 0) + int(value or 0)
    total["responses"] = total.get("responses", 0) + 1


def add_transcription_usage(total: dict[str, float], usage: dict[str, Any]) -> None:
    """...input_audio_transcription.completed -> usage: {type: duration, seconds} or tokens."""
    if usage.get("type") == "duration":
        total["transcription_seconds"] = total.get("transcription_seconds", 0) + float(
            usage.get("seconds") or 0
        )


def cost_usd(
    pricing_doc: dict[str, Any], realtime_model: str, transcribe_model: str, u: dict[str, float]
) -> float | None:
    """Cost of one session, or None when a needed price is missing from pricing.yaml."""
    models = pricing_doc.get("models", {})
    rt, tr = models.get(realtime_model), models.get(transcribe_model)
    if rt is None:
        return None
    a, t = rt["audio"], rt["text"]
    total: float = (
        (u.get("input_audio", 0) - u.get("cached_audio", 0)) * a["input"]
        + u.get("cached_audio", 0) * a["cached_input"]
        + (u.get("input_text", 0) - u.get("cached_text", 0)) * t["input"]
        + u.get("cached_text", 0) * t["cached_input"]
        + u.get("output_audio", 0) * a["output"]
        + u.get("output_text", 0) * t["output"]
    ) / PER
    seconds = u.get("transcription_seconds", 0)
    if seconds:
        if tr is None or tr.get("per_minute") is None:
            return None
        total += seconds / 60 * float(tr["per_minute"])
    return round(float(total), 6)
