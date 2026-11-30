"""C6 helpers on SYNTHETIC scores, plus group separation read from manifests (no audio is scored here)."""
import pathlib
import sys

import numpy as np
import pytest

ML = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ML / "c6"))
try:
    import c6
except ImportError as e:                                   # the Codex benchmark folder is outside the repository
    pytest.skip(f"local benchmark package unavailable: {e}", allow_module_level=True)


def test_groups_are_disjoint_and_exclude_holdouts():
    dev, check = set(c6.records("dev")), set(c6.records("check"))
    assert not dev & check and not dev & c6.SNAP_GROUPS
    assert len(c6.hw09_val_groups()) == 20 and not check & c6.hw09_val_groups()
    import json
    split = {c["group"]: c["split"] for c in json.loads((ML / "manifest" / "splits.json").read_text())["clips"]}
    assert {split[g] for g in dev} == {"train"} and {split[g] for g in check} == {"val"}


def test_threshold_is_lowest_within_both_caps_and_handles_ties():
    cry = np.array([True] * 5 + [False] * 200)
    clean = np.r_[np.ones(5), np.linspace(0, 0.5, 200)]
    quiet = np.r_[np.ones(5), np.linspace(0, 0.4, 200)]
    t = c6.choose_threshold({"clean": clean, "quiet": quiet}, cry)
    assert (clean[~cry] >= t).sum() == 3 and (quiet[~cry] >= t).sum() <= 5      # floor(200*1.5%)=3, floor(200*2.5%)=5
    assert (clean[~cry] >= np.nextafter(t, 0)).sum() == 4                       # any lower breaks the clean cap
    tied = np.r_[np.ones(5), np.full(200, 1 / 256)]
    assert (tied[~cry] >= c6.choose_threshold({"clean": tied, "quiet": tied}, cry)).sum() == 0


def test_gain_is_label_blind_and_limits_peaks():
    assert np.isclose(c6.window_gain(np.array([0.001, -0.001])), 10 ** 1.5)
    assert np.isclose(c6.window_gain(np.array([0.5, -0.2])) * 0.5, 0.98)


def test_combination_uses_both_inputs_and_keeps_probabilities():
    rng = np.random.default_rng(0)
    y = np.repeat([0, 1], 300)
    Z = c6.inputs(1 / (1 + np.exp(-(rng.normal(size=600) + 2 * y - 1))), np.clip(rng.random(600) * 0.02 + 0.05 * y, 0, 1))
    m = c6.fit_combo(Z, y)
    p = c6.combo_prob(m, Z)
    assert min(m["coef"]) > 0 and ((p > 0) & (p < 1)).all() and p[y == 1].mean() > p[y == 0].mean() + 0.3


def test_mcnemar_wilson_and_two_of_three():
    assert c6.mcnemar([1] * 5, [0] * 5) == (5, 0, 1 / 32)
    assert c6.mcnemar([1, 0], [1, 0])[2] == 1.0
    lo, hi = c6.wilson(6, 24)
    assert 0.11 < lo < 0.13 and 0.44 < hi < 0.46
    assert c6.clip_scores([[0.9, 0.1, 0.8], [0.9, 0.1, 0.1]]).tolist() == [0.8, 0.1]


def test_criteria_require_caps_and_margin():
    R = [{"cry": i < 10, "category": "cry" if i < 10 else "dog"} for i in range(110)]
    on = lambda k, f=0: np.array([i < k or 10 <= i < 10 + f for i in range(110)])  # noqa: E731
    mk = lambda q, f=0: {"clean": on(10), "quiet": on(q, f)}  # noqa: E731
    base = {"frozen": mk(1), "yamnet": mk(5), "combo": mk(8)}
    run = lambda al: c6.criteria({a: c6.tally(v, R) for a, v in al.items()}, al, R)[0]  # noqa: E731
    assert all(run(base).values())
    assert not run(dict(base, combo=mk(8, 3)))["S1_caps"]                       # 3 > floor(100 * 2.5 %) = 2
    assert not run(dict(base, combo=mk(6)))["S3_two_more_than_capped_arms"]
    assert run(dict(base, combo=mk(6), yamnet=mk(9, 3)))["S3_two_more_than_capped_arms"]   # over-cap rival ignored
