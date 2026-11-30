"""Audio loading (any libsndfile format) -> 16 kHz mono float, and training augmentations.

Augmentations approximate the playback-through-laptop-speaker -> electret mic -> ES8388
path and room conditions; they are applied to TRAINING clips only.
"""
from __future__ import annotations

import math
from functools import lru_cache

import numpy as np
import soundfile as sf
from scipy import signal

FS = 16000


def load(path: str, max_seconds: float | None = None) -> np.ndarray:
    info = sf.info(path)
    frames = -1 if max_seconds is None else int(max_seconds * info.samplerate)
    x, sr = sf.read(path, frames=frames, dtype="float32", always_2d=True)
    x = x.mean(axis=1)
    if sr != FS:
        g = math.gcd(int(sr), FS)
        x = signal.resample_poly(x, FS // g, int(sr) // g).astype(np.float32)
    return x


def to_pcm(x: np.ndarray) -> np.ndarray:
    return (np.clip(x, -1.0, 32767 / 32768) * 32768).astype(np.int16)


@lru_cache(maxsize=16)
def _bandpass(lo: int, hi: int):
    return signal.butter(2, [lo, hi], btype="bandpass", fs=FS, output="sos")


def pink(n: int, rng: np.random.Generator) -> np.ndarray:
    w = rng.normal(0, 1, n)
    b, a = [0.049922035, -0.095993537, 0.050612699, -0.004408786], [1, -2.494956002, 2.017265875, -0.522189400]
    y = signal.lfilter(b, a, w)
    return (y / (np.std(y) + 1e-12)).astype(np.float32)


def augment(x: np.ndarray, rng: np.random.Generator, noise_bank: list[np.ndarray] | None = None) -> np.ndarray:
    """One random device-like rendition of a clip."""
    y = x.astype(np.float32).copy()
    # speaker/mic band limits (laptop speakers roll off below ~200-400 Hz)
    lo = int(rng.uniform(150, 450))
    hi = int(rng.uniform(3500, 7600))
    y = signal.sosfilt(_bandpass(lo, hi), y).astype(np.float32)
    # small-room reverberation: exponentially decaying noise impulse response
    if rng.random() < 0.6:
        rt60 = rng.uniform(0.15, 0.6)
        n = int(FS * rt60)
        ir = rng.normal(0, 1, n) * np.exp(-6.9 * np.arange(n) / n)
        ir[0] = 1.0 / rng.uniform(0.3, 1.0)
        ir /= np.sqrt(np.sum(ir ** 2))
        y = signal.fftconvolve(y, ir)[: len(y)].astype(np.float32)
    # level: target RMS between -45 and -12 dBFS
    rms = np.sqrt(np.mean(y ** 2)) + 1e-9
    y *= 10 ** (rng.uniform(-45, -12) / 20) / rms
    # additive noise: pink/white floor and optionally a background clip from the noise bank
    floor_db = rng.uniform(-75, -45)
    y += 10 ** (floor_db / 20) * (pink(len(y), rng) if rng.random() < 0.5 else rng.normal(0, 1, len(y)).astype(np.float32))
    if noise_bank and rng.random() < 0.4:
        nb = noise_bank[rng.integers(len(noise_bank))]
        if len(nb) < len(y):
            nb = np.tile(nb, int(np.ceil(len(y) / len(nb))))
        start = rng.integers(0, len(nb) - len(y) + 1)
        seg = nb[start:start + len(y)]
        snr = rng.uniform(5, 25)
        ps, pn = np.mean(y ** 2) + 1e-12, np.mean(seg ** 2) + 1e-12
        y += seg * np.sqrt(ps / (pn * 10 ** (snr / 10)))
    return np.clip(y, -1.0, 0.999).astype(np.float32)


def silence_clip(rng: np.random.Generator, seconds: float = 5.0) -> np.ndarray:
    """Room-tone style 'silence': coloured noise at -80..-50 dBFS with occasional faint clicks."""
    n = int(FS * seconds)
    y = 10 ** (rng.uniform(-80, -50) / 20) * pink(n, rng)
    for _ in range(rng.integers(0, 3)):
        p = rng.integers(0, n - 50)
        y[p:p + 50] += 10 ** (rng.uniform(-50, -35) / 20) * rng.normal(0, 1, 50)
    return y.astype(np.float32)
