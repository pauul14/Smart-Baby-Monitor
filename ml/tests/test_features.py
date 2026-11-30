"""Feature-extractor tests with SYNTHETIC signals (offline): the firmware C code (via
feat_cli) is checked against an independent numpy implementation, and pitch/voicing
behaviour is checked on tones with known F0."""
import pathlib
import sys

import numpy as np
import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import featlib  # noqa: E402

FS = 16000


def tone(f0, secs=3.0, harmonics=6, amp=0.3, seed=0):
    t = np.arange(int(FS * secs)) / FS
    x = sum(np.sin(2 * np.pi * f0 * h * t) / h for h in range(1, harmonics + 1))
    x = amp * x / np.max(np.abs(x))
    return (x * 32767).astype(np.int16)


def noise(secs=3.0, amp=0.1, seed=1):
    r = np.random.default_rng(seed)
    return (np.clip(r.normal(0, amp, int(FS * secs)), -1, 1) * 32767).astype(np.int16)


def mel_bank():
    hz2mel = lambda f: 2595 * np.log10(1 + f / 700)
    mel2hz = lambda m: 700 * (10 ** (m / 2595) - 1)
    edges = mel2hz(np.linspace(hz2mel(125), hz2mel(7500), 34))
    f = np.arange(257) * FS / 512
    W = np.zeros((32, 257))
    for b in range(32):
        l, c, r = edges[b:b + 3]
        up = (f > l) & (f <= c)
        dn = (f > c) & (f < r)
        W[b, up] = (f[up] - l) / (c - l)
        W[b, dn] = (r - f[dn]) / (r - c)
    return W


def numpy_logmel(pcm):
    x = pcm.astype(np.float64) / 32768
    n = np.arange(512)
    hann = 0.5 - 0.5 * np.cos(2 * np.pi * n / 512)
    W = mel_bank()
    out = []
    for i in range(0, len(x) - 512 + 1, 256):
        fr = x[i:i + 512]
        fr = (fr - fr.mean()) * hann
        p = np.abs(np.fft.rfft(fr)) ** 2
        out.append(np.log(W @ p + 1e-7))
    return np.array(out)


@pytest.fixture(scope="module")
def frames():
    with featlib.Extractor(frames=True) as e:
        yield e


@pytest.fixture(scope="module")
def windows():
    with featlib.Extractor() as e:
        yield e


@pytest.mark.parametrize("sig", ["tone400", "tone150", "noise"])
def test_c_logmel_matches_numpy(frames, sig):
    pcm = {"tone400": tone(400), "tone150": tone(150), "noise": noise()}[sig]
    c = frames(pcm)[:, :32]
    ref = numpy_logmel(pcm)
    assert c.shape == ref.shape
    assert np.max(np.abs(c - ref)) < 2e-3, np.max(np.abs(c - ref))


def test_pitch_detection(frames):
    f400 = frames(tone(400))
    f150 = frames(tone(150))
    assert np.median(f400[:, 34]) == pytest.approx(400, rel=0.03)
    assert np.median(f150[:, 34]) == pytest.approx(150, rel=0.03)
    assert np.median(f400[:, 33]) > 0.9                      # harmonicity of a periodic tone


def test_window_voicing_features(windows):
    w400, w150, wn = windows(tone(400)), windows(tone(150)), windows(noise())
    assert w400.shape == (2, 72)                             # 3 s -> two complete 1.024 s windows
    assert w400[:, 66].min() > 0.95 and w400[:, 67].max() < 0.05
    assert w150[:, 67].min() > 0.95 and w150[:, 66].max() < 0.05
    assert wn[:, 66].max() < 0.1 and wn[:, 67].max() < 0.1


def test_gain_invariance_of_spectral_shape(windows):
    # whole-signal gain change (tone + -50 dBFS noise floor scaled together), as from mic gain/distance
    base = tone(400, amp=0.5).astype(np.float64) + noise(amp=0.003).astype(np.float64)
    a = windows(np.clip(base, -32768, 32767).astype(np.int16))
    b = windows((base * 0.1).astype(np.int16))
    assert np.max(np.abs(a[:, :32] - b[:, :32])) < 0.05          # shape features ~ gain independent
    assert a[0, 64] - b[0, 64] == pytest.approx(2 * np.log(10), abs=0.05)   # level differs by 20 dB


def test_deterministic(windows):
    x = noise(seed=5)
    assert np.array_equal(windows(x), windows(x))
