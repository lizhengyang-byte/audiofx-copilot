"""Deterministic test-signal synthesis.

No external audio assets are required: the tool synthesises drum / vocal / pad
/ full-mix stems so that validation is reproducible on any machine.  Swap in a
real stem by passing your own array to the pipeline.
"""

from __future__ import annotations

import numpy as np

from .dsp import _apply_sos, _hpf_sos, _lpf_sos, peaking, to_stereo

SR = 48000


def _env_ad(n: int, sr: float, attack_ms: float, decay_ms: float) -> np.ndarray:
    t = np.arange(n) / sr
    a = np.clip(t / max(1e-6, attack_ms * 1e-3), 0, 1)
    return a * np.exp(-t / max(1e-6, decay_ms * 1e-3))


def _kick(sr: int, rng) -> np.ndarray:
    n = int(0.35 * sr)
    t = np.arange(n) / sr
    f = 110 * np.exp(-t * 18) + 42
    phase = 2 * np.pi * np.cumsum(f) / sr
    body = np.sin(phase) * _env_ad(n, sr, 1.0, 140)
    click = rng.normal(0, 1, n) * _env_ad(n, sr, 0.5, 6) * 0.15
    return (body + click) * 0.9


def _snare(sr: int, rng) -> np.ndarray:
    n = int(0.25 * sr)
    noise = _apply_sos(rng.normal(0, 1, n)[:, None], _hpf_sos(sr, 3000, 12))[:, 0]
    return (noise * _env_ad(n, sr, 1.0, 90) * 0.5
            + np.sin(2 * np.pi * 180 * np.arange(n) / sr) * _env_ad(n, sr, 1.0, 40) * 0.25)


def _hat(sr: int, rng) -> np.ndarray:
    n = int(0.09 * sr)
    return _apply_sos(rng.normal(0, 1, n)[:, None], _hpf_sos(sr, 6000, 24))[:, 0] * _env_ad(n, sr, 0.5, 30) * 0.35


def drums(seconds: float = 4.0, sr: int = SR, seed: int = 1) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = int(seconds * sr)
    out = np.zeros((n, 2))
    beat = int(0.5 * sr)  # 120 BPM
    for i, start in enumerate(range(0, n - beat, beat)):
        k = _kick(sr, rng)
        out[start:start + len(k), :] += k[:, None]
        if i % 2 == 1:
            s = _snare(sr, rng)
            out[start:start + len(s), :] += s[:, None] * 0.8
        h = _hat(sr, rng)
        out[start + int(0.25 * sr):start + int(0.25 * sr) + len(h), :] += h[:, None]
        h2 = _hat(sr, rng)
        out[start + int(0.5 * sr):start + int(0.5 * sr) + len(h2), :] += h2[:, None] * 0.6
    return out


def bass(seconds: float = 4.0, sr: int = SR, seed: int = 2) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = int(seconds * sr)
    t = np.arange(n) / sr
    out = np.zeros((n, 2))
    notes = [55.0, 65.4, 73.4, 82.4]
    for i, t0 in enumerate(np.arange(0, seconds, 0.5)):
        n0 = int(0.48 * sr)
        tt = np.arange(n0) / sr
        f = notes[i % len(notes)]
        sig = (np.sin(2 * np.pi * f * tt) + 0.35 * np.sin(4 * np.pi * f * tt)
               + 0.12 * np.sin(6 * np.pi * f * tt))
        sig *= np.hanning(n0) * 0.55
        start = int(t0 * sr)
        out[start:start + n0, :] += sig[:, None]
    return out


def vocal(seconds: float = 4.0, sr: int = SR, seed: int = 3) -> np.ndarray:
    """Formant-shaped pulse train with vibrato and phrase envelope."""
    rng = np.random.default_rng(seed)
    n = int(seconds * sr)
    t = np.arange(n) / sr
    f0 = 180 + 25 * np.sin(2 * np.pi * 0.45 * t) + 4 * np.sin(2 * np.pi * 5.5 * t)
    phase = 2 * np.pi * np.cumsum(f0) / sr
    glottal = np.zeros(n)
    for h in range(1, 24):
        glottal += (1.0 / h) * np.sin(h * phase) * np.exp(-h / 14)
    formant_gain = np.zeros(n)
    for fc, bw, amp in [(650, 90, 1.0), (1100, 110, 0.7), (2600, 160, 0.45), (3400, 220, 0.25)]:
        formant_gain += _apply_sos(glottal[:, None], peaking(sr, fc, 12, fc / bw))[:, 0] * amp
    phrase = (0.5 - 0.5 * np.cos(2 * np.pi * t / 1.6)) ** 1.5
    phrase *= (t < seconds - 0.3)
    breath = _apply_sos(rng.normal(0, 1, n)[:, None], _hpf_sos(sr, 2000, 12))[:, 0] * 0.02
    sig = (formant_gain * 0.09 + breath) * phrase
    return np.stack([sig, sig * 0.98], axis=1)


def pad(seconds: float = 4.0, sr: int = SR, seed: int = 4) -> np.ndarray:
    n = int(seconds * sr)
    t = np.arange(n) / sr
    out = np.zeros((n, 2))
    for i, f in enumerate([220.0, 261.6, 329.6, 440.0]):
        vib = 1 + 0.002 * np.sin(2 * np.pi * (0.2 + i * 0.05) * t)
        sig = np.sin(2 * np.pi * f * vib * t) * (0.5 + 0.5 * np.sin(2 * np.pi * 0.3 * t + i))
        out[:, 0] += sig * 0.12
        out[:, 1] += sig * 0.10
    # gentle low-pass "room" tail so the pad is not a pure sine stack
    out = _apply_sos(out, _lpf_sos(sr, 8000))
    return out


def full_mix(seconds: float = 4.0, sr: int = SR) -> np.ndarray:
    d = drums(seconds, sr)
    b = bass(seconds, sr)
    v = vocal(seconds, sr)
    p = pad(seconds, sr)
    mix = d * 0.55 + b * 0.35 + v * 0.35 + p * 0.4
    mix = mix / (np.max(np.abs(mix)) + 1e-12) * 0.72
    return to_stereo(mix)


STEMS = {
    "drums": drums,
    "bass": bass,
    "vocal": vocal,
    "pad": pad,
    "full_mix": full_mix,
}


def make_stem(kind: str, seconds: float = 4.0, sr: int = SR) -> np.ndarray:
    if kind not in STEMS:
        raise ValueError(f"unknown stem {kind!r}; choose from {sorted(STEMS)}")
    x = to_stereo(STEMS[kind](seconds, sr))
    peak = np.max(np.abs(x)) + 1e-12
    if peak > 0.891:  # keep stems at or below -1 dBFS
        x = x * (0.891 / peak)
    return x


def sine(freq: float = 1000.0, seconds: float = 2.0, level_dbfs: float = -18.0, sr: int = SR) -> np.ndarray:
    n = int(seconds * sr)
    t = np.arange(n) / sr
    amp = 10 ** (level_dbfs / 20.0)
    s = amp * np.sin(2 * np.pi * freq * t)
    return np.stack([s, s], axis=1)


def impulse(seconds: float = 1.0, sr: int = SR) -> np.ndarray:
    n = int(seconds * sr)
    x = np.zeros((n, 2))
    x[0, :] = 0.5
    return x


def silence_tail(x: np.ndarray, tail_s: float = 0.6, sr: int = SR) -> np.ndarray:
    return np.vstack([x, np.zeros((int(tail_s * sr), 2))])
