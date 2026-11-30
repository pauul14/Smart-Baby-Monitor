"""C8 helpers on SYNTHETIC scores and features (no audio or cached scores are read)."""
import pathlib
import sys

import numpy as np
import pytest

ML = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ML / "c8"), str(ML / "c7"), str(ML / "c6")]
try:
    import c8
except ImportError as e:                                   # the Codex folders are outside the repository
    pytest.skip(f"local Codex package unavailable: {e}", allow_module_level=True)


def synthetic(n=200, seed=0):
    rng = np.random.default_rng(seed)
    y, folds = np.arange(n) % 4 == 0, np.arange(n) // 4 % 5
    inputs = rng.normal(size=(n, 2, 3, 73))
    inputs[y, :, :, :5] += 1.0
    return inputs, y, folds


def test_clip_inputs_use_the_strongest_window_and_only_adjacent_neighbours():
    X = np.zeros((2, 3, 72))
    X[:, :, 64] = [1.0, 4.0, 9.0]
    X[:, :, 68] = [0.1, 0.2, 0.6]
    p = np.array([[0.9, 0.5, 0.8], [0.2, 0.9, 0.5]])
    Z = c8.clip_inputs(p, X)
    L = np.log(p / (1 - p))
    assert Z.shape == (2, 14) and len(c8.INPUTS) == 14
    assert np.allclose(Z[0, :3], [L[0, 0], L[0, 1], L[0, 1:].mean()])            # window 2 is not adjacent to window 0
    assert np.allclose(Z[1, :3], [L[1, 1], L[1, 2], L[1, [0, 2]].mean()])
    assert np.allclose(Z[:, 3], [1.0, 4.0]) and np.allclose(Z[:, 11], [1.0 - 4.0, 4.0 - 5.0])
    assert np.allclose(Z[:, 13], [0.1 - 0.2, 0.2 - 0.35])
    assert np.allclose(c8.clip_inputs(p[:, None], X[:, None])[:, 0], Z)          # extra condition axis


def test_scored_folds_never_affect_either_fitted_stage():
    inputs, y, folds = synthetic()
    score = np.isin(folds, (0, 1))
    _, clip, m = c8.score_clips(inputs, y, folds, [2, 3, 4], score)
    y2, inputs2 = y.copy(), inputs.copy()
    y2[score] = ~y2[score]
    inputs2[folds == 1] += 50.0
    _, clip2, m2 = c8.score_clips(inputs2, y2, folds, [2, 3, 4], score)
    assert np.array_equal(m["coef"], m2["coef"]) and np.array_equal(clip[folds == 0], clip2[folds == 0])
    assert np.isnan(clip[~score]).all() and np.isfinite(clip[score]).all()
    with pytest.raises(AssertionError):
        c8.score_clips(inputs, y, folds, [1, 2, 3], score)


def test_inner_window_model_never_fits_the_fold_it_scores(monkeypatch):
    inputs, y, folds = synthetic()
    calls = []

    def fake(x, labels, confusers, fit, score, weight):
        calls.append((set(folds[fit]), set(folds[score])))
        assert weight == 1.0 and not confusers.any()
        return np.full((int(score.sum()), 2, 3), 0.5) + 0.01 * labels[score][:, None, None]

    monkeypatch.setattr(c8.cs, "fit_context", fake)
    c8.score_clips(inputs, y, folds, [2, 3, 4], np.isin(folds, (0, 1)))
    assert calls == [({3, 4}, {2}), ({2, 4}, {3}), ({2, 3}, {4}), ({2, 3, 4}, {0, 1})]


def test_improvement_needs_every_limit_except_the_quiet_floor():
    t = lambda ct, cf, qt, qf: {"clean": {"tp": ct, "cries": 148, "fp": cf, "noncry": 927},  # noqa: E731
                                "quiet": {"tp": qt, "cries": 148, "fp": qf, "noncry": 927}}
    ref = t(141, 8, 82, 16)
    assert c8.improves(t(126, 13, 83, 23), ref) and not all(c8.c7.gates(t(126, 13, 83, 23)).values())
    for bad in ((126, 13, 82, 23), (125, 13, 95, 23), (126, 14, 95, 23), (126, 13, 95, 24)):
        assert not c8.improves(t(*bad), ref)


def test_changes_counts_each_direction():
    assert c8.changes([1, 1, 0, 0], [1, 0, 1, 0]) == {"only_candidate": 1, "only_reference": 1}
