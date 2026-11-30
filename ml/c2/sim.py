"""Playback-path SIMULATION for candidate C2 (not measured board acoustics). See ml/c2/BENCHMARK.md.

render() returns the mixture plus the separately scaled signal and noise components so cry windows can be labelled
from the clean cry component. Window w of the firmware extractor covers samples [16384 w, 16384 w + 16640).
"""
from __future__ import annotations

import math
from functools import lru_cache

import numpy as np
from scipy import signal

FS = 16000
WIN, WIN_SPAN = 16384, 16640


@lru_cache(maxsize=64)
def _bp(lo: int, hi: int):
    return signal.butter(2, [lo, hi], btype="bandpass", fs=FS, output="sos")


@lru_cache(maxsize=4)
def _hp(fc: int):
    return signal.butter(1, fc, btype="highpass", fs=FS, output="sos")


def peaking(f0: float, gain_db: float, q: float = 1.0):
    a = 10 ** (gain_db / 40)
    w0 = 2 * math.pi * f0 / FS
    al = math.sin(w0) / (2 * q)
    b = np.array([1 + al * a, -2 * math.cos(w0), 1 - al * a])
    den = np.array([1 + al / a, -2 * math.cos(w0), 1 - al / a])
    return b / den[0], den / den[0]


def active_rms(x: np.ndarray) -> float:
    n = len(x) // 512
    if n == 0:
        return float(np.sqrt(np.mean(x.astype(np.float64) ** 2)) + 1e-12)
    e = np.mean(x[: n * 512].astype(np.float64).reshape(n, 512) ** 2, axis=1) + 1e-20
    act = e[e >= e.max() * 0.01]                 # frames within 20 dB of the loudest
    return float(np.sqrt(np.mean(act)))


def room_noise(n: int, rng: np.random.Generator) -> np.ndarray:
    w = rng.normal(0, 1, n)
    brown = signal.sosfilt(_hp(20), np.cumsum(rng.normal(0, 1, n)))
    b, a = [0.049922035, -0.095993537, 0.050612699, -0.004408786], [1, -2.494956002, 2.017265875, -0.522189400]
    pink = signal.lfilter(b, a, rng.normal(0, 1, n))
    mix = np.zeros(n)
    for comp, wgt in ((brown, rng.uniform(0, 1)), (pink, rng.uniform(0, 1)), (w, rng.uniform(0, 0.4))):
        mix += wgt * comp / (np.std(comp) + 1e-12)
    return (mix / (np.std(mix) + 1e-12)).astype(np.float32)


def render(x: np.ndarray, rng: np.random.Generator, level_db: tuple, floor_db: tuple, env_bank=None,
           env_snr: tuple | None = None, reverb_p: float = 0.6, eq_p: float = 0.5, band_p: float = 1.0,
           pad: bool = True):
    """One playback-like rendition. Returns (mix, sig, noise) float32 arrays of equal length."""
    y = x.astype(np.float64).copy()
    if rng.random() < band_p:
        y = signal.sosfilt(_bp(int(rng.uniform(150, 500)), int(rng.uniform(3500, 7500))), y)
    if rng.random() < eq_p:
        b, a = peaking(rng.uniform(800, 4000), rng.uniform(-6, 6), rng.uniform(0.7, 2.0))
        y = signal.lfilter(b, a, y)
    if rng.random() < reverb_p:
        rt60 = rng.uniform(0.15, 0.6)
        m = int(FS * rt60)
        ir = rng.normal(0, 1, m) * np.exp(-6.9 * np.arange(m) / m)
        ir[0] = 1.0 / rng.uniform(0.3, 1.0)
        ir /= np.sqrt(np.sum(ir ** 2))
        y = signal.fftconvolve(y, ir)[: len(y)]
    y *= 10 ** (rng.uniform(*level_db) / 20) / (active_rms(y) + 1e-12)
    lead = int(rng.uniform(1.0, 2.0) * FS) if pad else 0
    tail = 2 * FS if pad else 0
    sig = np.concatenate([np.zeros(lead), y, np.zeros(tail)])
    n = len(sig)
    noise = room_noise(n, rng).astype(np.float64) * 10 ** (rng.uniform(*floor_db) / 20) if floor_db else np.zeros(n)
    if env_bank and env_snr:
        e = env_bank[rng.integers(len(env_bank))].astype(np.float64)
        if len(e) < n:
            e = np.tile(e, int(np.ceil(n / len(e))))
        s = rng.integers(0, len(e) - n + 1)
        e = e[s:s + n]
        snr = rng.uniform(*env_snr)
        ref = active_rms(y) ** 2
        noise = noise + e * np.sqrt(ref / ((np.mean(e ** 2) + 1e-20) * 10 ** (snr / 10)))
    mix = sig + noise
    peak = np.max(np.abs(mix)) + 1e-12
    if peak > 0.999:                      # keep inside int16 range (ADC would clip; we scale instead, rare)
        mix, sig, noise = mix * (0.999 / peak), sig * (0.999 / peak), noise * (0.999 / peak)
    return mix.astype(np.float32), sig.astype(np.float32), noise.astype(np.float32)


def window_energy(x: np.ndarray, n_windows: int) -> np.ndarray:
    out = np.full(n_windows, 1e-20)
    for w in range(n_windows):
        seg = x[w * WIN: w * WIN + WIN_SPAN].astype(np.float64)
        if len(seg):
            out[w] = np.mean(seg ** 2) + 1e-20
    return out


def cry_labels(sig: np.ndarray, noise: np.ndarray, n_windows: int) -> np.ndarray:
    """1 = cry window (signal energy within 3 nats of the clip's loudest signal window and window SNR >= -3 dB),
    -1 = excluded (pauses or masked cry), never 0 for a cry clip."""
    es, en = window_energy(sig, n_windows), window_energy(noise, n_windows)
    loud = np.log(es) >= np.log(es.max()) - 3.0
    audible = 10 * np.log10(es / en) >= -3.0
    lab = np.where(loud & audible, 1, -1).astype(np.int8)
    lab[es < es.max() * 1e-4] = 0          # lead-in / tail padding: no cry content at all -> negative (amendment 1)
    return lab


# ---- condition definitions (BENCHMARK.md) ----------------------------------------------------------------------
BENCH = {
    "B1": dict(level_db=(-45, -35), floor_db=(-56, -50)),
    "B2": dict(level_db=(-55, -45), floor_db=(-56, -50)),
    "B3": dict(level_db=(-40, -30), floor_db=(-60, -54), env_snr=(0, 10)),
}
TRAIN_BROAD = dict(level_db=(-60, -15), floor_db=(-62, -45))
TRAIN_ENV_P, TRAIN_ENV_SNR = 0.35, (-2, 20)
