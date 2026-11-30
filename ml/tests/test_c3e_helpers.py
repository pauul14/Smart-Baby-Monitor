"""C3E helpers (ml/c2/c3e.py). SYNTHETIC data only; the ambient package and the reserved holdout are not read."""
import pathlib
import sys

import numpy as np

ML = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ML / "c2"))
sys.path.insert(0, str(ML))
import c3e  # noqa: E402
from test_model_parity_helper import prob  # noqa: E402


def test_episode_is_one_rising_edge_and_blocks_break_the_stream():
    g = np.array(["b0"] * 8 + ["b1"] * 4)
    p = np.array([0, .95, .95, .95, .95, .95, 0, 0] + [.95, .95, 0, 0])
    assert c3e.episodes(p, g, 0.9, 3, 5) == 1                 # one long episode in b0
    g2 = np.array(["b0"] * 6 + ["b1"] * 6)
    p2 = np.array([0, 0, 0, 0, .95, .95] + [.95, 0, 0, 0, 0, 0])
    assert c3e.episodes(p2, g2, 0.9, 2, 3) == 1               # b0 has 2-of-3 at its end
    assert c3e.episodes(p2, g2, 0.9, 3, 5) == 0               # 3 hits only if b0 and b1 were joined


def test_two_separate_episodes():
    g = np.array(["b"] * 12)
    p = np.array([.95, .95, .95, 0, 0, 0, 0, 0, .95, .95, .95, 0])
    assert c3e.episodes(p, g, 0.9, 3, 5) == 2


def test_poisson_ci_zero_and_one():
    assert c3e.poisson_ci(0, 1.0) == [0.0, 3.69]
    lo, hi = c3e.poisson_ci(1, 0.5)
    assert lo == 0.05 and hi == 11.14


def test_no64_export_ignores_level_exactly():
    rng = np.random.default_rng(0)
    X = rng.normal(size=(50, 72))
    P = {"mean": np.zeros(72).tolist(), "scale": np.ones(72).tolist(), "W1": rng.normal(size=(8, 72)),
         "b1": np.zeros(8).tolist(), "w2": rng.normal(size=8).tolist(), "b2": 0.0, "hidden": 8}
    W1 = np.array(P["W1"])
    W1[:, 64] = 0.0
    P["W1"] = W1.tolist()
    X2 = X.copy()
    X2[:, 64] += 5.0
    assert np.array_equal(prob(P, X), prob(P, X2))
