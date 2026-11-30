"""Host tests for the hardened acoustic-evaluation / notification runner. SYNTHETIC inputs only;
no serial port, audio playback, backend or hardware is used."""
import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "hw"))
import evaluate_acoustic as ea  # noqa: E402
import session_common as sc  # noqa: E402

ID_OK = "#ID,fw=bm-main,ver=0.2.0,build=Nov 18 2026 21:08:54,boot_id=5,model=cry-abc,thr=0.88,feat=BMFEAT1,dump=0,net=1"


class FakeClock:
    def __init__(self):
        self.t = 1000.0

    def now(self):
        return self.t

    def sleep(self, s):
        self.t += s


class FakeLog:
    def __init__(self, clock):
        self.clock, self.lines = clock, []

    def add(self, line, dt=0.0):
        self.lines.append((self.clock.t + dt, line))

    def since(self, t0, tag):
        return [l for t, l in self.lines if t >= t0 and tag in l]


# ---- positive identification ----------------------------------------------------------
def test_identity_absent_is_stop():
    c = FakeClock()
    with pytest.raises(SystemExit, match="no #ID line"):
        sc.require_identity(FakeLog(c), 0, {"model": "cry-abc"}, now=c.now, sleep=c.sleep)


def test_identity_wrong_model_is_stop():
    c = FakeClock(); log = FakeLog(c); log.add(ID_OK.replace("cry-abc", "cry-other"))
    with pytest.raises(SystemExit, match="does not match"):
        sc.require_identity(log, 0, {"model": "cry-abc", "thr": 0.88}, now=c.now, sleep=c.sleep)


def test_identity_banner_alone_is_not_enough():
    c = FakeClock(); log = FakeLog(c)
    log.add("#AUDIO,codec_ack=1,codec_cfg=1,i2s=1,bad_reg=0xff,model=cry-abc,thr=0.88,hidden=8")
    with pytest.raises(SystemExit):
        sc.require_identity(log, 0, {"model": "cry-abc"}, now=c.now, sleep=c.sleep)


def test_identity_match_passes():
    c = FakeClock(); log = FakeLog(c); log.add(ID_OK)
    got = sc.require_identity(log, 0, {"model": "cry-abc", "thr": 0.88, "net": 1}, now=c.now, sleep=c.sleep)
    assert got["model"] == "cry-abc" and got["dump"] == 0


# ---- source independence and minimums -------------------------------------------------
SPLITS = {"a": {"split": "test", "group": "g1"}, "b": {"split": "train", "group": "g2"},
          "c": {"split": "test", "group": "g2"}}


def test_independence_rejects_train_clip_and_shared_group():
    ea.check_independence([{"clip_id": "a"}], SPLITS)
    with pytest.raises(SystemExit):
        ea.check_independence([{"clip_id": "b"}], SPLITS)
    with pytest.raises(SystemExit):
        ea.check_independence([{"clip_id": "c"}], SPLITS)      # its group also appears in train


def rows(n_cry=20, fams=("speech", "music", "household_env")):
    r = [{"clip_id": f"c{i}", "label": "cry", "family": "cry"} for i in range(n_cry)]
    r += [{"clip_id": f"n{i}", "label": "noncry", "family": fams[i % len(fams)]} for i in range(21)]
    return r


def test_minimums_enforced():
    ea.check_minimums(rows())
    with pytest.raises(SystemExit):
        ea.check_minimums(rows(n_cry=19))
    with pytest.raises(SystemExit):
        ea.check_minimums(rows(fams=("speech", "household_env")))       # no music


# ---- trial outcomes: detection vs delivery failures --------------------------------------
class FakeBackend:
    def __init__(self, alert=None, rec=None):
        self.alert, self.rec = alert, rec

    def cry_alert_after(self, t_ms, until_ms):
        return self.alert, self.rec


def trial(label, wins, event, backend):
    c = FakeClock(); log = FakeLog(c)
    def play(r):
        for i, p in enumerate(wins):
            log.add(f"#WIN,t={i},prob={p:.3f},level=-10.0,valid=1", dt=1.0 + i)
        if event:
            log.add("#EVT,seq=9,t=1,type=cry,state=start,value=0.00,conf=0.9,ref=0", dt=3.0)
        c.sleep(6.0)
        return 6.0
    r = {"clip_id": "x", "label": label, "family": "cry" if label == "cry" else "speech", "category": "k"}
    return ea.run_trial(1, r, log, play, backend, 0.88, now=c.now, sleep=c.sleep)


def test_invalid_trial_preserved_with_reason():
    t = trial("cry", [0.9, 0.9], True, FakeBackend())
    assert t["outcome"] == "invalid" and "fewer than 3" in t["reason"]


def test_detected_and_delivered_with_latency():
    t = trial("cry", [0.9, 0.95, 0.9], True,
              FakeBackend({"id": 7, "created_at_ms": 1_004_000, "captured_at_ms": 1_003_000},
                          {"notified_at_client_ms": 1_009_000, "client_offset_ms": 1000}))
    assert t["outcome"] == "detected_delivered" and t["alert_id"] == 7
    assert t["playback_to_notification_ms"] == 1_009_000 - 1000 - 1_000_000
    assert t["event_to_notification_ms"] == 1_009_000 - 1000 - 1_003_000     # from the device cry event


def test_detection_failure_separate_from_delivery_failure():
    miss = trial("cry", [0.1, 0.2, 0.1], False, FakeBackend())
    undelivered = trial("cry", [0.9, 0.9, 0.9], True, FakeBackend({"id": 3, "created_at_ms": 1, "captured_at_ms": 1}, None))
    no_alert = trial("cry", [0.9, 0.9, 0.9], True, FakeBackend(None, None))
    fp = trial("noncry", [0.9, 0.9, 0.9], True, FakeBackend(None, None))
    assert miss["outcome"] == "no_detection"
    assert undelivered["outcome"] == "detected_alert_no_receipt"
    assert no_alert["outcome"] == "detected_no_backend_alert"
    assert fp["outcome"] == "false_positive_no_backend_alert"
    s = ea.summarize([miss, undelivered, no_alert, fp, trial("cry", [0.9, 0.9], True, FakeBackend())], 0.88)
    n = s["notification"]
    assert n["detection_failures"] == 1 and n["delivery_failures"] == 2 and n["delivered"] == 0
    assert s["confusion"] == {"tp": 2, "fn": 1, "fp": 1, "tn": 0}
    assert len(s["invalid_trials"]) == 1 and s["counts"]["invalid"] == 1


# ---- COMPLETE only when minimums hold ----------------------------------------------------
def test_finish_writes_incomplete_when_minimums_fail(tmp_path, monkeypatch):
    monkeypatch.setattr(sc, "HW", tmp_path)
    s = sc.Session("T01", "eval")
    for i in range(50):
        s.accept({"i": i})
    s.reject({"i": 99}, "fewer than 3 valid audio windows")
    assert s.finish(required=0, ok=False) is False
    assert (s.dir / "INCOMPLETE.json").exists() and not (s.dir / "COMPLETE.json").exists()
    assert json.loads((s.dir / "INCOMPLETE.json").read_text())["rejections"][0]["reason"].startswith("fewer")


def test_no_unsupported_output_latency_bound_in_report():
    s = ea.summarize([trial("cry", [0.9, 0.9, 0.9], True, FakeBackend())], 0.88)
    text = json.dumps(s)
    assert "0.3" not in text and "UNMEASURED" in text


# ---- HW-07 setup checks + provisional label (main() with fakes; no playback, no hardware) ----------------------
EP = {"name": "Speakers (Realtek(R) Audio)", "form_factor": 1, "id": "{0.0.0.00000000}.{x}", "volume_pct": 100.0,
      "muted": False}


def _run_main(tmp_path, monkeypatch, answers, reads):
    import builtins
    import datetime as dt
    import time
    frozen = json.loads((ROOT / "ml" / "models" / "frozen.json").read_text())
    log = tmp_path / "serial.log"
    ts = dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds")
    log.write_text(f"{ts}\t[ 1000] #ID,fw=bm-main,ver=0.2.0,build=Nov 19 2026 19:52:46,boot_id=7,"
                   f"model={frozen['model_id']},thr={frozen['threshold']:.2f},feat=BMFEAT1,dump=0,net=1,buz=muted\n")
    monkeypatch.setattr(sc, "HW", tmp_path)
    it = iter(answers)
    monkeypatch.setattr(builtins, "input", lambda prompt="": next(it))
    rd = iter(reads)
    played = []
    rc = ea.main(["--session", "PRV1", "--log", str(log), "--silence", "0", "--expect-volume", "100",
                  "--expect-distance-cm", "40"], play=lambda r: played.append(r["clip_id"]) or 1.0,
                 now=time.time, sleep=lambda s: None, read=lambda: next(rd, None) or dict(EP))
    return rc, played, tmp_path / "eval_PRV1"


def test_unmeasured_distance_plays_nothing(tmp_path, monkeypatch):
    rc, played, d = _run_main(tmp_path, monkeypatch, ["laptop speakers", "100", "about 40 cm"], [])
    assert rc == 2 and played == []
    inc = json.loads((d / "INCOMPLETE.json").read_text())
    assert "not measured" in inc["aborted"] and "PROVISIONAL" in inc["provisional"]


def test_volume_change_mid_run_stops_and_keeps_trials(tmp_path, monkeypatch):
    ok = [dict(EP)] * 8                                   # setup reads (S1, S2, S3, measured, confirm, S4) + 2 trials
    rc, played, d = _run_main(tmp_path, monkeypatch, ["laptop speakers", "100", "40 cm", "measured"],
                              ok + [dict(EP, volume_pct=60.0)])
    assert rc == 1 and len(played) == 2
    rep = json.loads((d / "report.json").read_text())
    assert rep["stopped"].startswith("S4 before trial 3") and "PROVISIONAL" in rep["provisional"]
    assert rep["setup"]["distance_cm"] == 40.0 and rep["setup"]["S3_distance"] is True
    assert (d / "trials.csv").exists() and (d / "INCOMPLETE.json").exists()


def test_report_carries_provisional_label_and_never_claims_external_mic():
    assert "ONBOARD microphone" in ea.PROVISIONAL and "do not satisfy the external-microphone requirement" in ea.PROVISIONAL
