"""OBS-04: generate synthetic audio fixtures for the @live voice tests.

Run (Docker only; needs OPENAI_API_KEY in .env or the environment):
    make audio-fixtures

Writes tests/e2e/fixtures/audio/<id>.wav plus manifest.yaml (provenance and licence). The
clips are AI-generated speech (OpenAI TTS, model and voice recorded per file). No child's voice
is used. silence.wav is generated locally and needs no key.

Facts used (docs/research/openai-realtime.md §I, accessed 2026-11-27):
- POST /v1/audio/speech with model, voice, input, instructions, response_format "wav".
- gpt-4o-mini-tts is deprecated (shutdown 2027-01-06); owner decision 2026-11-27 to use it.
- Usage policy: clear disclosure to end users that the TTS voice is AI-generated.
"""

import json
import os
import sys
import urllib.request
import wave
from datetime import UTC, datetime
from pathlib import Path

MODEL = "gpt-4o-mini-tts"
VOICE = "marin"
INSTRUCTIONS = "Speak clearly and calmly, like an Indian school student answering a teacher."
SOURCE = "https://developers.openai.com/api/docs/guides/text-to-speech"
DISCLOSURE = (
    "AI-generated voice (OpenAI TTS), not a human voice. Used only as test input; never played "
    "to end users."
)

# id -> text. Hinglish is written in Latin script, as children type and say it.
CLIPS = {
    "two_sixths": "Two sixths.",
    "three_fourths": "Three-fourths.",
    "reasoning": "Half is two quarters. Two quarters plus one quarter is three quarters.",
    "eleven_twelfths": "Eleven twelfths.",
    "test_lo": "Is chapter ka test lo.",
    "three_ninths": "Three ninths.",
    "two_fifths": "Two fifths.",
    "nau_gyarah": "Nau gyarah.",
    "haan": "Haan.",
    "bas_karo": "Bas karo.",
    "aadha": "Aadha.",
    "five_sixths": "Five sixths.",
    "seven_eighths": "Seven eighths.",
    # Phase 4 voice scenarios
    "yesterday_i_go": "Yesterday I go to school.",
    "yesterday_i_went": "Yesterday I went to school.",
    "why_evaporate": "Why does water evaporate?",
    "prediction_clothes": "Yes, they will dry. The water goes into the air as water vapour.",
}

# Phase 6: an adult guardian speaking to the parent assistant (SCN-PARENT-01/02).
PARENT_INSTRUCTIONS = "Speak clearly and calmly, like an Indian parent talking to an assistant."
PARENT_CLIPS = {
    "parent_maths_month": "How did my child's Maths improve this month?",
    "parent_move_science": "Move Wednesday Science to 7 PM.",
    "parent_yes": "Yes, confirm.",
}

# LANG-05 accent-neutrality set: one sentence, several accents (docs/research/openai-realtime.md
# §J: gpt-4o-mini-tts lets prompts control accent). Same words must get the same grade.
ACCENTS = {
    "indian": "Speak clearly, like an Indian school student, with an Indian English accent.",
    "tamil": "Speak clearly, like a school student from Tamil Nadu, with a Tamil-accented English.",
    "bengali": "Speak clearly, like a school student from West Bengal, with a Bengali-accented English.",
}
ACCENT_SENTENCES = {"yesterday_i_go": "Yesterday I go to school.",
                    "yesterday_i_went": "Yesterday I went to school."}


def silence(path: Path, seconds: float = 1.0, rate: int = 24_000) -> None:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * int(seconds * rate))


def speak(text: str, key: str, base: str, instructions: str = INSTRUCTIONS) -> bytes:
    body = json.dumps({"model": MODEL, "voice": VOICE, "input": text,
                       "instructions": instructions, "response_format": "wav"}).encode()
    req = urllib.request.Request(  # noqa: S310  # fixed https URL from configuration
        f"{base.rstrip('/')}/audio/speech", data=body, method="POST",
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=60) as r:  # noqa: S310
        return bytes(r.read())


def main(out: Path) -> int:
    out.mkdir(parents=True, exist_ok=True)
    silence(out / "silence.wav")
    entries = [{"id": "silence", "file": "silence.wav", "text": None,
                "generator": "python wave module (zeros)", "licence": "no content"}]
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not key:
        print("OPENAI_API_KEY is not set: wrote silence.wav only; speech clips not generated.")
    else:
        base = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1")
        for clip_id, text in CLIPS.items():
            (out / f"{clip_id}.wav").write_bytes(speak(text, key, base))
            entries.append({"id": clip_id, "file": f"{clip_id}.wav", "text": text})
            print(f"wrote {clip_id}.wav")
        for clip_id, text in PARENT_CLIPS.items():
            (out / f"{clip_id}.wav").write_bytes(speak(text, key, base, PARENT_INSTRUCTIONS))
            entries.append({"id": clip_id, "file": f"{clip_id}.wav", "text": text,
                            "instructions": PARENT_INSTRUCTIONS})
            print(f"wrote {clip_id}.wav")
        for sentence_id, text in ACCENT_SENTENCES.items():
            for accent, instructions in ACCENTS.items():
                clip_id = f"{sentence_id}_{accent}"
                (out / f"{clip_id}.wav").write_bytes(speak(text, key, base, instructions))
                entries.append({"id": clip_id, "file": f"{clip_id}.wav", "text": text,
                                "instructions": instructions})
                print(f"wrote {clip_id}.wav")
    now = datetime.now(UTC).isoformat(timespec="seconds")
    lines = [
        "# OBS-04 provenance manifest, written by scripts/make_audio_fixtures.py. Do not edit.",
        f"generated_at: {now}",
        f"model: {MODEL}",
        f"voice: {VOICE}",
        f"instructions: {json.dumps(INSTRUCTIONS)}",
        f"source: {SOURCE}",
        f"disclosure: {json.dumps(DISCLOSURE)}",
        "licence: OpenAI API output under the OpenAI terms and usage policies (see source).",
        "children_voices: none",
        "clips:",
    ]
    for e in entries:
        lines.append(f"  - {json.dumps(e, ensure_ascii=False)}")
    (out / "manifest.yaml").write_text("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1] if len(sys.argv) > 1 else "tests/e2e/fixtures/audio")))
