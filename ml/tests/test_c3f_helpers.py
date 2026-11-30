"""C3F helpers (ml/c2/c3f.py) and the HW-09 capture plan (ml/c2/c3f_plan.py outputs).
SYNTHETIC device files only; no validation data, reserved holdout, test split or final playlist is read."""
import csv
import json
import pathlib
import sys

import numpy as np
import pytest

ML = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ML / "c2"))
sys.path.insert(0, str(ML))
import c3f  # noqa: E402


def _session(path, clips):
    """clips: list of (clip, group, category, y-list)."""
    X, y, clip, group, cat, win = [], [], [], [], [], []
    for c, g, k, ys in clips:
        for i, v in enumerate(ys):
            X.append(np.full(72, float(i))); y.append(v); clip.append(c); group.append(g); cat.append(k); win.append(i)
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez(path, X=np.array(X, np.float32), y=np.array(y, np.int8), clip=np.array(clip), group=np.array(group),
             category=np.array(cat), window=np.array(win), feature_version=np.array("BMFEAT2"))
    return path


def test_device_multi_offsets_and_keep_inference(tmp_path):
    a = _session(tmp_path / "Sh9t30" / "features.npz", [("dac:a", "dac:a", "infant_cry_hungry", [-1, 1, 1, -1])])
    b = _session(tmp_path / "Sh9t36" / "features.npz", [("esc50:b", "esc50:b", "crying_baby", [1, 1, -1]),
                                                        ("silence:S:0", "silence:S", "silence", [0, 0])])
    d = c3f.device_multi([a, b], [True, True])
    assert len(d["y"]) == 9 and d["sessions"] == ["Sh9t30", "Sh9t36"]
    assert [(t["start"], t["end"]) for t in d["trials"]] == [(0, 4), (4, 7), (7, 9)]
    assert d["keep"].tolist() == [False, True, True, False, True, True, False, True, True]
    assert [t["cry"] for t in d["trials"]] == [True, True, False]
    d0 = c3f.device_multi([a], [False])                   # file without 'keep' and no inference -> nothing kept
    assert not d0["keep"].any()


def test_session_file_requires_exactly_one_match(tmp_path, monkeypatch):
    monkeypatch.setattr(c3f, "DEV", tmp_path)
    with pytest.raises(SystemExit):
        c3f.session_file("h9t30")
    _session(tmp_path / "X1h9t30" / "features.npz", [("dac:a", "dac:a", "infant_cry_hungry", [1])])
    assert c3f.session_file("h9t30").parent.name == "X1h9t30"
    _session(tmp_path / "X2h9t30" / "features.npz", [("dac:a", "dac:a", "infant_cry_hungry", [1])])
    with pytest.raises(SystemExit):
        c3f.session_file("h9t30")


def _acc(**kw):
    base = dict(cv_recall=0.8, val_tp=13, val_n=20, tp_by_dist={"h9v30": 7, "h9v36": 6}, comp_tp={"c3d": 12, "c3e": 13},
                holdout_ep=1, amb_dev_ep=0, amb_fires=0, sim_ok=True, parity=1e-6)
    base.update(kw)
    return c3f.acceptance(**base)


def test_acceptance_boundaries():
    assert _acc()["credible"]
    assert not _acc(val_tp=12)["credible"]
    assert not _acc(val_n=19)["credible"]
    assert not _acc(tp_by_dist={"h9v30": 9, "h9v36": 4})["credible"]
    assert not _acc(comp_tp={"c3d": 14, "c3e": 13})["credible"]
    assert not _acc(holdout_ep=2)["credible"]
    assert not _acc(amb_dev_ep=2)["credible"]
    assert not _acc(amb_fires=1)["credible"]
    assert not _acc(cv_recall=0.69)["credible"]
    assert not _acc(sim_ok=False)["credible"]
    assert not _acc(parity=2e-4)["credible"]


def test_comparator_rules_are_the_recorded_ones():
    assert c3f.comparator("c3d")[1] == (0.9, 3, 5)
    assert c3f.comparator("c3e")[1] == (0.9, 3, 5)


def test_hw09_plan_partitions_cap_and_no_reuse():
    rd = lambda p: list(csv.DictReader(open(p, encoding="utf-8")))  # noqa: E731
    man = ML / "manifest"
    blocks = {b: rd(man / f"playback_hw09_{b}.csv") for b in ("t30", "t36", "v30", "v36")}
    plan = json.loads((ML / "reports" / "hw09_capture_plan.json").read_text())
    assert plan["trials_total"] == sum(len(v) for v in blocks.values()) + 4 <= 40
    assert all(r["split"] == "train" for b in ("t30", "t36") for r in blocks[b])
    assert all(r["split"] == "val" for b in ("v30", "v36") for r in blocks[b])
    groups = [r["group"] for v in blocks.values() for r in v]
    assert len(groups) == len(set(groups))
    seen = set()
    for f in ("playback_train.csv", "playback_val_hw08f.csv", "playback_test.csv", "playback_final_next.csv",
              "playback_final_next_d2.csv"):
        seen |= {r["group"] for r in rd(man / f)}
    assert not set(groups) & seen
    assert all(r["label"] == "cry" for v in blocks.values() for r in v)


def test_operator_flags_are_metadata_only(tmp_path):
    p = _session(tmp_path / "Sh9v30" / "features.npz", [("dac:a", "dac:a", "infant_cry_hungry", [1, 1]),
                                                        ("dac:b", "dac:b", "infant_cry_hungry", [1, 1]),
                                                        ("ambient:S:0", "ambient:S", "ambient_room", [0, 0])])
    z = dict(np.load(p))
    z["trial_conditions"] = np.array(json.dumps({"dac:a": ["obscured", "chopping"], "ambient:S:0": ["ambient", "chickens"]}))
    np.savez(p, **z)
    d = c3f.device_multi([p], [True])
    assert [t["condition"] for t in d["trials"]] == ["obscured", "unflagged", "ambient"]
    assert len(d["trials"]) == 3 and d["keep"].tolist() == [True] * 6          # nothing removed or relabelled
    assert c3f.by_condition([True, False], d["trials"][:2]) == {"obscured": {"tp": 1, "n": 1}, "unflagged": {"tp": 0, "n": 1}}


def test_c3g_per_domain_balance_only_changes_oversampling(monkeypatch):
    import c3g
    captured = {}

    class M:
        def fit(self, Z, y):
            captured["y"] = y.copy()
            return self
    monkeypatch.setattr(c3g.S, "make_model", lambda h, a: M())
    X = np.random.default_rng(0).normal(size=(30, 4))
    y = np.array([1] * 2 + [0] * 8 + [1] * 15 + [0] * 5)        # sim: 2 pos / 8 neg ; board: 15 pos / 5 neg
    dom = np.array([0] * 10 + [1] * 20)
    c3g.fit_db(X, y, dom, 8, 0.01)
    yy = captured["y"]
    assert len(yy) == 30 + 6 and yy.sum() == 17 + 6            # sim positives topped up 2 -> 8; board untouched


def test_c3h_exclusions_only_unkeep_declared_positive_windows(tmp_path):
    import c3h
    a = _session(tmp_path / "Sh9t36" / "features.npz", [("dac:a", "dac:a", "infant_cry_tired", [1, 1, 1, -1]),
                                                        ("ambient:S:0", "ambient:S", "ambient_room", [0, 0])])
    dv = c3h.device_multi([a], [True])
    out = c3h.apply_exclusions(dv, [a], [{"session": "Sh9t36", "clip": "dac:a", "window": 1}])
    assert out["keep"].tolist() == [True, False, True, False, True, True]
    assert out["y"].tolist() == dv["y"].tolist()                       # labels untouched: excluded, not relabelled
    with pytest.raises(AssertionError):                                # a non-matching entry is refused
        c3h.apply_exclusions(dv, [a], [{"session": "Sh9t36", "clip": "dac:a", "window": 9}])
    with pytest.raises(AssertionError):                                # a non-cry window cannot be excluded
        c3h.apply_exclusions(dv, [a], [{"session": "Sh9t36", "clip": "ambient:S:0", "window": 0}])
