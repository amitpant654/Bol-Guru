"""Phase 5 audio suite: the mixing math is right (SNR, echo, determinism). Keyless."""

import importlib.util
import math
from pathlib import Path
from types import ModuleType

import pytest

SCRIPT = Path("/scripts/mix_audio.py")


def mix() -> ModuleType:
    if not SCRIPT.exists():
        pytest.skip("scripts/ not mounted")
    spec = importlib.util.spec_from_file_location("mix_audio", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def tone(n: int = 24_000, rate: int = 24_000) -> list[float]:
    return [8000 * math.sin(2 * math.pi * 440 * i / rate) for i in range(n)]


@pytest.mark.parametrize("snr", [20.0, 10.0, 5.0, 0.0])
def test_noise_is_mixed_at_the_requested_snr(snr: float) -> None:
    m = mix()
    signal = tone()
    noise = m.white(len(signal))
    mixed = m.mix_at_snr(signal, noise, snr)
    added = [x - s for x, s in zip(mixed, signal, strict=True)]
    measured = 20 * math.log10(m.rms(signal) / m.rms(added))
    assert abs(measured - snr) < 0.05


def test_echo_adds_a_delayed_copy_and_noise_is_deterministic() -> None:
    m = mix()
    signal = [0.0] * 10 + [1000.0] + [0.0] * 10_000
    out = m.echo(signal, 24_000, delay_s=0.1, gain=0.5)
    assert out[10] == 1000.0 and out[10 + 2400] == 500.0
    assert m.white(100) == m.white(100) and m.pink(100) == m.pink(100)


def test_every_condition_is_defined_and_babble_uses_speech() -> None:
    m = mix()
    assert {"clean", "white_0db", "echo", "babble_5db"} <= set(m.CONDITIONS)
    assert m.BACKGROUND_CLIP not in m.TASK_CLIPS
