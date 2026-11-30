"""C4 patch features / labels / row rule on SYNTHETIC data only (no validation, test or dev-evidence data read)."""
import pathlib
import sys

import numpy as np

ML = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ML / "c4"))
import c4  # noqa: E402


def test_patch_geometry_and_definitions():
    rng = np.random.default_rng(0)
    F = rng.normal(size=(143, 36)).astype(np.float32)        # 2.304 s snapshot -> 143 frames -> 5 decisions
    P = c4.patches(F)
    assert P.shape == (5, c4.DIM) and c4.DIM == 562
    M = F[16:80, :32]
    ref = np.sort(M, axis=0)[12]
    R = (M - ref).reshape(16, 4, 32).mean(1)
    assert np.allclose(P[1, :512], R.ravel(), atol=1e-5)
    assert np.allclose(P[1, 512:528], F[16:80, 33].reshape(16, 4).mean(1), atol=1e-6)
    env = M.mean(0) - M.mean()
    assert np.allclose(P[1, 528:560], env, atol=1e-5)
    E = np.sort(F[16:80, 32])
    assert np.isclose(P[1, 560], E[57]) and np.isclose(P[1, 561], E[57] - E[6])
    assert c4.patches(F[:63]).shape == (0, c4.DIM)


def test_patch_is_level_invariant_except_level_scalars():
    rng = np.random.default_rng(1)
    F = rng.normal(size=(80, 36)).astype(np.float32)
    G = F.copy()
    G[:, :33] += 3.0                                         # louder by 3 nats in every band and log-energy
    a, b = c4.patches(F)[0], c4.patches(G)[0]
    assert np.allclose(a[:560], b[:560], atol=1e-5) and np.isclose(b[560] - a[560], 3.0, atol=1e-5)


def test_band_snr_labels_keep_quiet_inband_cry():
    fs = 16000
    t = np.arange(fs * 4) / fs
    sig = np.zeros_like(t)
    sig[fs:3 * fs] = 0.003 * np.sin(2 * np.pi * 450 * t[fs:3 * fs])          # in-band tone ~ -53 dBFS
    rng = np.random.default_rng(2)
    from scipy import signal
    lp = signal.butter(4, 150, btype="lowpass", fs=fs, output="sos")
    noise = signal.sosfilt(lp, rng.normal(0, 1, len(t)))                     # room rumble below 150 Hz
    noise *= 0.006 / np.std(noise)
    st = c4.patch_starts(1 + (len(t) - 512) // 256)
    lab = c4.cry_labels(sig, noise, st)
    full_snr = 10 * np.log10(np.mean(sig[fs:3 * fs] ** 2) / np.mean(noise ** 2))
    assert full_snr < -3                                                     # old full-band rule would exclude it
    assert (lab == 1).any() and set(lab.tolist()) <= {-1, 0, 1}


def test_train_rows_rule():
    d = {"rid": np.array([0, 0, 0, 0, 1, 1, 1, 1, 1, 1, 1, 1]), "y": np.array([1, 1, 1, 1, 0, 0, 0, 0, 0, 0, 0, -1])}
    rows = c4.train_rows(d, np.array([True, True]))
    assert rows.tolist() == [0, 3]          # label 1: (pidx+rid)%3==0 -> 0,3; label 0: (pidx+1)%8==0 -> idx 11 is -1, never
