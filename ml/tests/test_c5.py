"""C5 context features vs the C extractor (BMFEAT1 windows) on SYNTHETIC audio; no real data read."""
import pathlib
import sys

import numpy as np

ML = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ML / "c5"))
import c5  # noqa: E402


def test_context_matches_c_extractor_on_aligned_windows():
    rng = np.random.default_rng(7)
    fs = 16000
    t = np.arange(int(3.2 * fs)) / fs
    x = 0.02 * rng.normal(size=len(t)) + 0.05 * np.sin(2 * np.pi * 420 * t) * (np.sin(2 * np.pi * 1.3 * t) > 0)
    pcm = (np.clip(x, -1, 1) * 32767).astype(np.int16)
    with c5.featlib.Extractor(frames=True) as exF, c5.featlib.Extractor() as exW:
        F, W = exF(pcm), exW(pcm)
    C = c5.context(F)
    assert C.shape[1] == 72 and len(W) >= 2
    for w in range(len(W)):                       # patch 4w spans frames [64w, 64w+64) = BMFEAT1 window w
        assert np.allclose(C[4 * w], W[w], atol=2e-3, rtol=1e-3), (w, np.max(np.abs(C[4 * w] - W[w])))
    Fe = c5.features(F)
    assert Fe.shape == (len(C), c5.DIM) and c5.DIM == 634
