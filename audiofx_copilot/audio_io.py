"""Small audio I/O helpers (stdlib only, so the demo runs everywhere)."""

from __future__ import annotations

import wave
from pathlib import Path

import numpy as np


def write_wav(path: str | Path, x: np.ndarray, sr: int = 48000) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    x = np.asarray(x, dtype=np.float64)
    if x.ndim == 1:
        x = np.stack([x, x], axis=1)
    x = np.clip(x, -1.0, 1.0)
    pcm = (x * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as f:
        f.setnchannels(pcm.shape[1])
        f.setsampwidth(2)
        f.setframerate(sr)
        f.writeframes(pcm.tobytes())
    return path


def read_wav(path: str | Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path), "rb") as f:
        sr = f.getframerate()
        ch = f.getnchannels()
        frames = f.readframes(f.getnframes())
    data = np.frombuffer(frames, dtype=np.int16).astype(np.float64) / 32767.0
    if ch > 1:
        data = data.reshape(-1, ch)
    else:
        data = np.stack([data, data], axis=1)
    return data, sr
