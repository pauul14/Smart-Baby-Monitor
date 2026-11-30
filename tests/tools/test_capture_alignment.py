"""Capture-label alignment: live rule (tools/hw/capture_training.contained_window) and the post-hoc salvage bounds
(ml/diag/capture_alignment). SYNTHETIC timestamps only."""
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "hw"))
sys.path.insert(0, str(ROOT / "ml" / "diag"))
sys.path.insert(0, str(ROOT / "ml"))
pytest.importorskip("winsound")
import capture_training as ct  # noqa: E402
import capture_alignment as ca  # noqa: E402

T0, T1 = 100.0, 107.0                     # PlaySound called at T0, returned at T1 (7 s clip)


def test_live_rule_boundaries():
    first_ok = T0 + ct.START_LAT_MAX + ct.EPS_MAX + ct.SPAN     # earliest admissible window log time
    assert ct.contained_window(first_ok, T0, T1)
    assert not ct.contained_window(first_ok - 0.001, T0, T1)     # could include pre-playback silence
    last_ok = T1 - ct.END_LAT_MAX
    assert ct.contained_window(last_ok, T0, T1)
    assert not ct.contained_window(last_ok + 0.001, T0, T1)      # could include post-playback silence
    assert not ct.contained_window(T0 + 0.5, T0, T1)             # the classic leading edge window
    assert not ct.contained_window(T1 + 1.0, T0, T1)             # the classic trailing window (collected up to +1.2 s)


def test_short_clip_has_no_contained_window():
    assert not any(ct.contained_window(T0 + k * 0.1, T0, T0 + 1.3) for k in range(40))


def test_window_times_parse_last_part_only():
    lines = [(1.0, "[ 10] #FEAT,7,0,1,2"), (1.1, "[ 11] #FEAT,7,5,1,2"), (2.1, "[ 12] #FEAT,8,5,3")]
    assert ct.window_times(lines) == {7: 1.1, 8: 2.1}


def _tau(first_time, n, step=1.024):
    return {w: first_time + (w - 10) * step for w in range(9, 11 + n + 1)}


def test_salvage_bounds_are_consistent_and_conservative():
    # truth: playback starts at p=50.2 for D=6.9 s; before = p - 0.1; windows log every 1.024 s
    p, D = 50.2, 6.9
    before = p - 0.1
    tau = {w: 49.0 + (w - 10) * 1.024 for w in range(5, 25)}
    w_first = min(w for w, t in tau.items() if t >= before + 0.3)
    c = p + D + 0.05 + 1.2 + 0.02                                 # collection instant
    w_last = max(w for w, t in tau.items() if t <= c)
    lo, hi = ca.bound_start(tau, w_first, w_last, D)
    assert lo <= p <= hi                                          # the truth is inside the bounded interval
    kept = [w for w in range(w_first, w_last + 1) if ca.contained(tau[w], lo, hi, D)]
    for w in kept:                                                # every kept window is truly inside the clip
        assert tau[w] - ca.SPAN >= p - 1e-9 and tau[w] <= p + D + 1e-9
    assert kept and kept[0] > w_first and kept[-1] < w_last       # both edge windows are dropped


def test_salvage_missing_timestamp_returns_none():
    tau = {10: 1.0, 11: 2.0}
    assert ca.bound_start(tau, 10, 11, 1.5) is None               # neighbours 9 and 12 unknown
