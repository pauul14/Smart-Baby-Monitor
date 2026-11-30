"""C7 helpers on SYNTHETIC scores, plus fold and class-name checks (no audio is scored here)."""
import pathlib
import sys

import numpy as np
import pytest

ML = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ML / "c7"), str(ML / "c6")]
try:
    import c7
except ImportError as e:                                   # the Codex folders are outside the repository
    pytest.skip(f"local Codex package unavailable: {e}", allow_module_level=True)


def test_refits_never_see_the_outer_fold_or_the_rows_own_fold():
    for outer in range(5):
        cal = (outer + 1) % 5
        for f in range(5):
            assert {outer, f} <= c7.excluded(f, outer) and len(c7.excluded(f, outer)) == 2
        assert c7.excluded(outer, outer) == c7.excluded(cal, outer)      # one refit for threshold and scored folds


def test_frozen_input_picks_the_matching_refit_and_rejects_missing_scores():
    folds = np.arange(5).repeat(2)
    refits = {}
    for a in range(5):
        for b in range(a + 1, 5):
            S = np.full((10, 2, 3), np.nan)
            S[np.isin(folds, (a, b))] = 10 * a + b
            refits[frozenset((a, b))] = S
    S = c7.frozen_input(refits, folds, 0)
    assert [int(S[folds == k][0, 0, 0]) for k in range(5)] == [1, 1, 2, 3, 4]
    refits[frozenset((0, 3))][:] = np.nan
    with pytest.raises(AssertionError):
        c7.frozen_input(refits, folds, 0)


def test_threshold_matches_codex_for_two_of_three_and_folds_match():
    rng = np.random.default_rng(1)
    y, w = np.arange(200) < 40, rng.random((200, 2, 3))
    assert c7.cut_for(c7.AGG["2of3"](w), y) == c7.cs.threshold_for(w, y)
    clip = c7.AGG["max"](w)
    t = c7.cut_for(clip, y)
    assert (clip[~y, 0] >= t).sum() <= 2 and (clip[~y, 1] >= t).sum() <= 4          # floor(160*1.5%), floor(160*2.5%)
    assert tuple(c7.CAPS.values()) == c7.cs.CAPS and tuple(c7.FLOORS.values()) == c7.cs.RECALL_FLOORS
    assert c7.AGG["2of3"](np.array([0.9, 0.1, 0.8])) == 0.8 and c7.AGG["max"](np.array([0.9, 0.1, 0.8])) == 0.9


def test_gate_counts_are_the_declared_integers():
    assert c7.limits(148, 927) == {"clean": {"min_tp": 126, "max_fp": 13}, "quiet": {"min_tp": 89, "max_fp": 23}}
    t = lambda ct, cf, qt, qf: {"clean": {"tp": ct, "cries": 148, "fp": cf, "noncry": 927},  # noqa: E731
                                "quiet": {"tp": qt, "cries": 148, "fp": qf, "noncry": 927}}
    assert all(c7.gates(t(126, 13, 89, 23)).values())
    for bad in ((125, 13, 89, 23), (126, 14, 89, 23), (126, 13, 88, 23), (126, 13, 89, 24)):
        assert list(c7.gates(t(*bad)).values()).count(False) == 1


def test_classes_exist_and_candidate_has_no_category_weights():
    import zipfile
    with zipfile.ZipFile(c7.c6.BD / "models" / "google.tflite") as z:
        labels = z.read("yamnet_label_list.txt").decode().splitlines()
    assert all(labels.count(n) == 1 for n in c7.CLASSES) and len(set(c7.CLASSES)) == 8
    rng = np.random.default_rng(0)
    y = np.repeat([0, 1], 200)
    Z = rng.normal(size=(400, 10))
    Z[:, 0] += 2 * y
    Z[:, 5] -= 2 * y
    m = c7.fit_lr(Z, y, c7.C)
    assert m["coef"][0] > 0.5 and m["coef"][5] < -0.5                                # signs are learned, not imposed


def test_best_arm_ignores_arms_over_the_caps():
    mk = lambda q, ok: {"within_caps": ok, "quiet": {"tp": q, "fp": 1}, "clean": {"tp": 9, "fp": 1}}  # noqa: E731
    assert c7.best_arm({"a": mk(5, True), "b": mk(9, False), "c": mk(6, True)}) == "c"
    assert c7.best_arm({"b": mk(9, False)}) is None
