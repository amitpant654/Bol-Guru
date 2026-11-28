"""Phase 5 audio suite (REL-02, OBS-04): mix the synthetic speech fixtures with noise, echo and
background speech at several signal-to-noise ratios. Standard library only.

Run (after `make audio-fixtures`):  make audio-mix
Writes tests/e2e/fixtures/audio/mixed/<clip>__<condition>.wav and mixed/manifest.yaml.
Noise is synthetic (seeded white / pink); background speech is another fixture clip, so no
child's voice is ever used.
"""

import array
import math
import random
import sys
import wave
from pathlib import Path

TASK_CLIPS = ["two_sixths", "three_fourths", "nau_gyarah", "yesterday_i_go", "yesterday_i_went",
              "bas_karo", "aadha", "five_sixths"]
BACKGROUND_CLIP = "why_evaporate"  # another voice talking in the room
CONDITIONS = {  # name -> (kind, snr_db)
    "clean": ("none", None),
    "white_20db": ("white", 20.0), "white_10db": ("white", 10.0),
    "white_5db": ("white", 5.0), "white_0db": ("white", 0.0),
    "pink_10db": ("pink", 10.0),
    "echo": ("echo", None),
    "babble_10db": ("babble", 10.0), "babble_5db": ("babble", 5.0),
}


def read(path: Path) -> tuple[int, array.array]:
    with wave.open(str(path)) as w:
        assert w.getnchannels() == 1 and w.getsampwidth() == 2, f"{path}: need 16-bit mono"
        samples = array.array("h", w.readframes(w.getnframes()))
        return w.getframerate(), samples


def write(path: Path, rate: int, samples: list[float]) -> None:
    clipped = array.array("h", (max(-32768, min(32767, int(round(x)))) for x in samples))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(clipped.tobytes())


def rms(xs: list[float] | array.array) -> float:
    return math.sqrt(sum(float(x) * float(x) for x in xs) / max(len(xs), 1))


def white(n: int, seed: int = 7) -> list[float]:
    rng = random.Random(seed)
    return [rng.gauss(0.0, 1.0) for _ in range(n)]


def pink(n: int, seed: int = 11) -> list[float]:
    """Pink-ish noise: a simple one-pole low-pass of white noise (energy falls with frequency)."""
    out, y = [], 0.0
    for x in white(n, seed):
        y = 0.97 * y + 0.03 * x
        out.append(y)
    return out


def echo(signal: list[float], rate: int, delay_s: float = 0.18, gain: float = 0.5) -> list[float]:
    d = int(rate * delay_s)
    return [x + (gain * signal[i - d] if i >= d else 0.0) for i, x in enumerate(signal)]


def mix_at_snr(signal: list[float], noise: list[float], snr_db: float) -> list[float]:
    """Scale `noise` so that 20*log10(rms(signal)/rms(noise)) == snr_db, then add."""
    noise = (noise * (len(signal) // max(len(noise), 1) + 1))[: len(signal)]
    scale = rms(signal) / (rms(noise) * 10 ** (snr_db / 20)) if rms(noise) else 0.0
    return [s + scale * n for s, n in zip(signal, noise, strict=True)]


def condition(signal: list[float], rate: int, kind: str, snr: float | None,
              background: list[float]) -> list[float]:
    if kind == "none":
        return list(signal)
    if kind == "echo":
        return echo(signal, rate)
    noise = {"white": white, "pink": pink}.get(kind)
    src = noise(len(signal)) if noise else background
    assert snr is not None
    return mix_at_snr(signal, src, snr)


def main(audio: Path) -> int:
    out = audio / "mixed"
    out.mkdir(exist_ok=True)
    rate, bg = read(audio / f"{BACKGROUND_CLIP}.wav")
    lines = ["# Phase 5 audio suite, written by scripts/mix_audio.py. Synthetic noise and TTS only.",
             "files:"]
    for clip in TASK_CLIPS:
        r, samples = read(audio / f"{clip}.wav")
        assert r == rate, "fixtures must share one sample rate"
        signal = [float(x) for x in samples]
        for name, (kind, snr) in CONDITIONS.items():
            write(out / f"{clip}__{name}.wav", rate, condition(signal, rate, kind, snr, list(bg)))
            lines.append(f"  - {{clip: {clip}, condition: {name}, kind: {kind}, snr_db: {snr}}}")
    (out / "manifest.yaml").write_text("\n".join(lines) + "\n")
    print(f"wrote {len(TASK_CLIPS) * len(CONDITIONS)} files to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1] if len(sys.argv) > 1 else "tests/e2e/fixtures/audio")))
