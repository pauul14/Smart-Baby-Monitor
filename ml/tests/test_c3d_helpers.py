"""C3D trial scoring helpers (ml/c2/c3d.py). SYNTHETIC probabilities only."""
import pathlib
import sys

import numpy as np

ML = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ML / "c2"))
import c3d  # noqa: E402


def _trials():
    # trial A: cry, 5 windows; trial B: non-cry, 4 windows; trial C: cry, 3 windows
    return [{"clip": "A", "cry": True, "start": 0, "end": 5, "seconds": 5.12},
            {"clip": "B", "cry": False, "start": 5, "end": 9, "seconds": 4.096},
            {"clip": "C", "cry": True, "start": 9, "end": 12, "seconds": 3.072}]


def test_rule_is_confined_to_each_trial():
    # A ends with one hit, B starts with one hit: 2-of-3 must NOT combine them across the trial boundary
    p = np.array([0, 0, 0, 0, 0.99, 0.99, 0, 0, 0, 0.99, 0.99, 0])
    m = c3d.dev_metrics(p, _trials(), 0.9, 2, 3)
    assert (m["tp"], m["fn"], m["fp"], m["tn"]) == (1, 1, 0, 1)
    assert m["recall"] == 0.5 and m["fa_rate"] == 0.0


def test_false_alarm_per_hour_uses_noncry_audio_only():
    p = np.array([0] * 5 + [0.99, 0.99, 0, 0] + [0] * 3)
    m = c3d.dev_metrics(p, _trials(), 0.9, 2, 3)
    assert m["fp"] == 1 and abs(m["fa_per_hour"] - 3600 / 4.096) < 1e-6


def test_wilson_interval():
    lo, hi = c3d.wilson(8, 15)
    assert 0.29 < lo < 0.31 and 0.75 < hi < 0.78
    assert c3d.wilson(0, 25)[0] == 0.0


def test_fold_matches_build():
    sys.path.insert(0, str(ML))
    import build  # noqa: E402
    for g in ("dac:abc", "esc50:100032", "silence:train:3"):
        assert c3d.fold_of(g) == build.fold_of(g)
