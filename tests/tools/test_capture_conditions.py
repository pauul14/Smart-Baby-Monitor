"""HW-09 operator condition flags in tools/hw/capture_training.py (MOCKED board, playback and endpoint; no hardware).
A flagged (even 'obscured') trial is kept with its flag; no-playback trials are labelled ambient non-cry with the
operator's description; no trial is added or replaced."""
import builtins
import json
import pathlib
import sys

import numpy as np
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "hw"))
import capture_training as ct  # noqa: E402
import session_common  # noqa: E402


def test_condition_record_rules():
    assert ct.condition_record("cry", "n", "") == {"condition": "none", "condition_note": ""}
    assert ct.condition_record("cry", "o", " chopping ")["condition"] == "obscured"
    assert ct.condition_record("cry", "a", "chickens")["condition_note"] == "chickens"
    for bad in (("cry", "a", ""), ("cry", "o", " "), ("cry", "x", "z"), ("ambient", "", "")):
        with pytest.raises(ValueError):
            ct.condition_record(*bad)
    assert ct.condition_record("ambient", "", "chickens outside") == {"condition": "ambient",
                                                                      "condition_note": "chickens outside"}


class FakeLog:
    def __init__(self):
        self.n = 0

    def since(self, t, tag):
        if tag != "#FEAT":
            return []
        self.n += 1
        lines = []
        for w in (self.n * 10, self.n * 10 + 1):
            for part in range(6):
                lines.append(f"#FEAT,{w},{part}," + ",".join(["0.5"] * 12))
        return lines

    def since_t(self, t, tag):
        return []


def test_flagged_trials_are_kept_and_ambient_trials_labelled(tmp_path, monkeypatch):
    rows = [{"clip_id": f"dac:c{i}", "label": "cry", "category": "infant_cry_hungry", "group": f"dac:g{i}",
             "path": "x.wav", "split": "val"} for i in range(3)]
    monkeypatch.setattr(ct, "read_manifest", lambda p, s: rows)
    monkeypatch.setattr(ct, "LogTail", lambda p: FakeLog())
    monkeypatch.setattr(ct, "require_identity", lambda *a, **k: {"build": "x", "boot_id": "1"})
    monkeypatch.setattr(session_common, "HW", tmp_path / "hw")
    monkeypatch.setattr(ct, "ROOT", tmp_path)
    import evaluate_acoustic as ea
    import mic_response as mr
    monkeypatch.setattr(ea, "setup_checks", lambda ses, a, r: ({"confirmed_endpoint": {}, "distance_cm": 30.0}, None))
    monkeypatch.setattr(mr, "check_unchanged", lambda a, b: None)
    monkeypatch.setattr(mr, "read_endpoint", lambda: {})
    monkeypatch.setattr(ct, "prepare", lambda p: ("tmp.wav", 5.0))
    monkeypatch.setattr(ct, "play_timed", lambda tmp: (1000.0, 1005.0))
    monkeypatch.setattr(ct.time, "sleep", lambda s: None)
    answers = iter(["", "chopping in kitchen, chickens outside",   # block conditions (empty -> asked again)
                    "",                                              # PLAYBACK ABOUT TO BEGIN -> Enter
                    "n",                                             # clip 1
                    "o", "loud chopping most of the clip",           # clip 2 obscured
                    "x", "a", "",  "chickens",                       # clip 3: bad code, then a, empty note, note
                    "", "chickens outside",                          # ambient 1 (empty -> asked again)
                    "chopping stopped, quiet"])                      # ambient 2
    monkeypatch.setattr(builtins, "input", lambda prompt="": next(answers))
    monkeypatch.setattr(sys, "argv", ["ct", "--session", "T1h9v30", "--log", "x", "--manifest", "m.csv",
                                      "--splits", "val", "--expect-volume", "100", "--expect-distance-cm", "30",
                                      "--silence-episodes", "2", "--noplay-category", "ambient", "--flag-conditions",
                                      "--feature-version", "BMFEAT2"])
    ct.main()
    with pytest.raises(StopIteration):
        next(answers)                                                # every scripted answer was consumed
    d = np.load(tmp_path / "ml" / "data" / "device" / "T1h9v30" / "features.npz")
    trials = json.loads(str(d["trial_conditions"]))
    assert len(trials) == 5                                          # 3 clips + 2 ambient, nothing added/replaced
    assert trials["dac:c1"] == ["obscured", "loud chopping most of the clip"]
    assert trials["dac:c2"] == ["audible", "chickens"]
    assert trials["ambient:T1h9v30:0"] == ["ambient", "chickens outside"]
    assert str(d["block_conditions"]) == "chopping in kitchen, chickens outside"
    assert set(d["category"].tolist()) == {"infant_cry_hungry", "ambient_room"}
    assert "silence" not in " ".join(d["clip"].tolist())
    assert len(d["condition"]) == len(d["X"])
    assert "obscured" in d["condition"].tolist()
    rec = sorted((tmp_path / "hw" / "capture_T1h9v30").glob("*COMPLETE.json"))   # fake log: no contained window
    assert len(rec) == 1
    done = json.loads(rec[0].read_text())
    assert done["flags"]["obscured"] == 1 and done["flags"]["ambient"] == 2 and done["accepted"] == 5
    cues = (tmp_path / "hw" / "capture_T1h9v30" / "cues.jsonl").read_text()
    assert "PLAYBACK ABOUT TO BEGIN" in cues


def test_parse_obscured_and_reused_setup(tmp_path):
    assert ct.parse_obscured("none", 10) == [] and ct.parse_obscured(" 3, 7 3", 10) == [3, 7]
    for bad in ("", "0", "11", "x"):
        with pytest.raises((ValueError,)):
            ct.parse_obscured(bad, 10)
    ep = {"id": "e", "name": "Speakers (Realtek(R) Audio)", "volume_pct": 100, "muted": False}
    d = tmp_path / "capture_A"
    d.mkdir()
    (d / "setup.json").write_text(json.dumps({"S3_distance": True, "distance_cm": 30.0, "confirmed_endpoint": ep,
                                              "attempts": [1]}))
    import mic_response as mr
    s, r = ct.reused_setup(d, 30.0, ep, mr.check_unchanged)
    assert r is None and s["reused_from"] == "capture_A" and "attempts" not in s
    assert ct.reused_setup(d, 36.0, ep, mr.check_unchanged)[1]                          # other distance -> stop
    assert ct.reused_setup(d, 30.0, dict(ep, muted=True), mr.check_unchanged)[1]        # muted -> stop
    assert ct.reused_setup(d, 30.0, dict(ep, volume_pct=50), mr.check_unchanged)[1]     # volume changed -> stop


def test_end_mode_one_question_keeps_every_trial(tmp_path, monkeypatch):
    rows = [{"clip_id": f"dac:c{i}", "label": "cry", "category": "infant_cry_hungry", "group": f"dac:g{i}",
             "path": "x.wav", "split": "val"} for i in range(3)]
    monkeypatch.setattr(ct, "read_manifest", lambda p, s: rows)
    monkeypatch.setattr(ct, "LogTail", lambda p: FakeLog())
    monkeypatch.setattr(ct, "require_identity", lambda *a, **k: {"build": "x", "boot_id": "1"})
    monkeypatch.setattr(session_common, "HW", tmp_path / "hw")
    monkeypatch.setattr(ct, "ROOT", tmp_path)
    import mic_response as mr
    ep = {"id": "e", "name": "Speakers (Realtek(R) Audio)", "volume_pct": 100, "muted": False}
    prev = tmp_path / "evidence" / "hardware" / "capture_P"
    prev.mkdir(parents=True)
    (prev / "setup.json").write_text(json.dumps({"S3_distance": True, "distance_cm": 30.0, "confirmed_endpoint": ep}))
    monkeypatch.setattr(mr, "read_endpoint", lambda: ep)
    monkeypatch.setattr(ct, "prepare", lambda p: ("tmp.wav", 5.0))
    monkeypatch.setattr(ct, "play_timed", lambda tmp: (1000.0, 1005.0))
    monkeypatch.setattr(ct.time, "sleep", lambda s: None)
    answers = iter(["",                     # PLAYBACK ABOUT TO BEGIN
                    "4", "2",              # out of range -> asked again -> clip 2 obscured
                    "chickens outside, chopping at times"])
    monkeypatch.setattr(builtins, "input", lambda prompt="": next(answers))
    monkeypatch.setattr(sys, "argv", ["ct", "--session", "T2h9v30", "--log", "x", "--manifest", "m.csv", "--splits", "val",
                                      "--expect-volume", "100", "--expect-distance-cm", "30", "--noplay-trials", "2",
                                      "--noplay-category", "ambient", "--flag-conditions", "--flag-mode", "end",
                                      "--reuse-setup", "capture_P", "--feature-version", "BMFEAT2"])
    ct.main()
    with pytest.raises(StopIteration):
        next(answers)
    d = np.load(tmp_path / "ml" / "data" / "device" / "T2h9v30" / "features.npz")
    trials = json.loads(str(d["trial_conditions"]))
    assert len(trials) == 5
    assert trials["dac:c1"] == ["obscured", "end-of-block flag"]
    assert trials["dac:c0"][0] == "not_reported_obscured"
    assert trials["ambient:T2h9v30:1"] == ["ambient", "chickens outside, chopping at times"]
    assert len(d["condition"]) == len(d["X"]) and "obscured" in d["condition"].tolist()
    setup = json.loads((tmp_path / "hw" / "capture_T2h9v30" / "setup.json").read_text())
    assert setup["reused_from"] == "capture_P"


def test_room_mode_asks_only_what_was_audible(tmp_path, monkeypatch):
    rows = [{"clip_id": f"dac:c{i}", "label": "cry", "category": "infant_cry_hungry", "group": f"dac:g{i}",
             "path": "x.wav", "split": "val"} for i in range(3)]
    monkeypatch.setattr(ct, "read_manifest", lambda p, s: rows)
    monkeypatch.setattr(ct, "LogTail", lambda p: FakeLog())
    monkeypatch.setattr(ct, "require_identity", lambda *a, **k: {"build": "x", "boot_id": "1"})
    monkeypatch.setattr(session_common, "HW", tmp_path / "hw")
    monkeypatch.setattr(ct, "ROOT", tmp_path)
    import mic_response as mr
    ep = {"id": "e", "name": "Speakers (Realtek(R) Audio)", "volume_pct": 100, "muted": False}
    prev = tmp_path / "evidence" / "hardware" / "capture_P"
    prev.mkdir(parents=True)
    (prev / "setup.json").write_text(json.dumps({"S3_distance": True, "distance_cm": 30.0, "confirmed_endpoint": ep}))
    monkeypatch.setattr(mr, "read_endpoint", lambda: ep)
    monkeypatch.setattr(ct, "prepare", lambda p: ("tmp.wav", 5.0))
    monkeypatch.setattr(ct, "play_timed", lambda tmp: (1000.0, 1005.0))
    monkeypatch.setattr(ct.time, "sleep", lambda s: None)
    answers = iter(["", "", "chickens outside"])          # Enter; empty description -> asked again; description
    monkeypatch.setattr(builtins, "input", lambda prompt="": next(answers))
    monkeypatch.setattr(sys, "argv", ["ct", "--session", "T3h9v30", "--log", "x", "--manifest", "m.csv", "--splits", "val",
                                      "--expect-volume", "100", "--expect-distance-cm", "30", "--noplay-trials", "2",
                                      "--noplay-category", "ambient", "--flag-conditions", "--flag-mode", "room",
                                      "--reuse-setup", "capture_P", "--feature-version", "BMFEAT2"])
    ct.main()
    with pytest.raises(StopIteration):
        next(answers)
    trials = json.loads(str(np.load(tmp_path / "ml" / "data" / "device" / "T3h9v30" / "features.npz")["trial_conditions"]))
    assert len(trials) == 5 and trials["dac:c0"][0] == "not_flagged"
    assert trials["ambient:T3h9v30:0"] == ["ambient", "chickens outside"]
