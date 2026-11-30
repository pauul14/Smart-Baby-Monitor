"""stuck_alert_check (step G / F5) on SYNTHETIC status samples and key logs (no hardware, no backend).

Model: device uptime u (ms) maps to host time BASE + u/1000. Two UP presses at device t1, t2. The device reports a
snapshot every `period` ms (uptime + state); the backend row changes `post` s after the snapshot; the checker polls
every 0.5 s."""
import json
import pathlib
import sqlite3
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "hw"))
import stuck_alert_check as sc  # noqa: E402

BASE = 1000.0
T1, T2 = 100_000, 103_000            # device ms of the two UP presses


def keys(*extra):
    return [(BASE + T1 / 1000, "UP", T1), (BASE + T2 / 1000, "UP", T2), *extra]


def run_device(state_at, period=5200, phase=700, post=0.25, until_ms=150_000, start_ms=90_000):
    """Backend rows as the checker would sample them (host t every 0.5 s)."""
    snaps, u = [], start_ms + phase
    while u <= until_ms:
        snaps.append((u, state_at(u), BASE + u / 1000 + post))
        u += period
    rows, t = [], BASE + start_ms / 1000
    while t <= BASE + until_ms / 1000 + 5:
        vis = [s for s in snaps if s[2] <= t]
        if vis:
            u, st, _ = vis[-1]
            rows.append({"t": t, "state": st, "uptime_ms": u, "last_seen_ms": int(vis[-1][2] * 1000)})
        t += 0.5
    return rows


def correct(u):                       # F5 fixed: one condition, expires T_A after the LAST press
    return "alert" if T1 <= u < T2 + 10_000 else "normal"


def test_constants_are_the_declared_derivation():
    assert sc.T_A == 10.0 and sc.L_MON == 0.25 and sc.W_MAX == 9.565 and sc.D_MAX == 4.515 and sc.S_MAX == 0.55
    assert sc.A_OBS == pytest.approx(24.88)
    stats = json.loads((ROOT / "evidence/offline/g3_timing/g3_timing_stats.json").read_text())
    assert stats["report_interval_ms"]["max"] == 9565 and stats["report_interval_ms"]["n"] == 443
    assert sc.D_MAX == pytest.approx((9565 - 5050) / 1000)


def test_precondition_needs_30s_fresh_normal():
    rows = lambda f, lag=2.0: [{"t": t / 2, "state": f(t / 2), "last_seen_ms": int((t / 2 - lag) * 1000)}  # noqa: E731
                               for t in range(0, 61)]
    assert sc.precondition(rows(lambda t: "normal"))[0]
    ok, why = sc.precondition(rows(lambda t: "alert" if t > 20 else "normal"))
    assert not ok and "not evaluable" in why                       # e.g. rh_high active (HW-05)
    assert not sc.precondition(rows(lambda t: "normal", lag=20))[0]
    assert not sc.precondition(rows(lambda t: "normal")[:20])[0] and not sc.precondition([])[0]


@pytest.mark.parametrize("phase", range(0, 5200, 400))
def test_correct_device_passes_at_every_report_phase(phase):
    r = sc.analyse(keys(), 2, run_device(correct, phase=phase), "normal")
    assert r["pass"], (phase, r)
    lo, hi = r["info"]["expiry_bracket_device_s"]
    assert lo < 10.0 <= hi                                         # expiry bracketed around T_A on the device clock


def test_original_15s_rule_is_reported_separately_and_does_not_decide():
    # snapshots at 112.95 s (alert, 50 ms before expiry) and 118.15 s (normal): a correct device whose first
    # 'normal' report is seen ~15.6-16.1 s after the 2nd press
    r = sc.analyse(keys(), 2, run_device(correct, phase=2150, post=0.4), "normal")
    assert r["pass"]
    o = r["info"]["original_15s"]
    assert o["result"] is False and r["info"]["backend_normal_after_2nd_press_host_s"] > 15.0
    assert "original_15s" not in r["checks"]


def test_latched_alert_like_hw03_fails():
    r = sc.analyse(keys(), 2, run_device(lambda u: "alert" if u >= T1 else "normal"), "alert")
    assert not r["pass"] and not r["checks"]["G3b_expired_at_timer"] and not r["checks"]["G4_stays_normal_15s"]


def test_expiry_at_the_first_press_timer_fails_held():
    r = sc.analyse(keys(), 2, run_device(lambda u: "alert" if T1 <= u < T1 + 10_000 else "normal", phase=0,
                                         period=1000), "normal")
    assert not r["checks"]["G3a_held_until_TA"]


# ---- boundaries on the device clock ---------------------------------------------------------------------------
def snaps_rows(points, seen_lag=0.3):
    """points: [(uptime ms, state)] -> sampled rows (one per snapshot, plus repeats)."""
    rows = []
    for u, st in points:
        t = BASE + u / 1000 + seen_lag
        rows.append({"t": t, "state": st, "uptime_ms": u, "last_seen_ms": int(t * 1000)})
    return rows


def hold_tail(start):
    return [(start + k * 5000, "normal") for k in range(1, 5)]


def test_boundary_held_window():
    exp = T2 + 10_250
    ok = snaps_rows([(T2 + 1, "alert"), (T2 + 9_999, "alert"), (T2 + 10_000, "normal"), (exp, "normal"), *hold_tail(exp)])
    assert sc.analyse(keys(), 2, ok, "normal")["checks"]["G3a_held_until_TA"]          # normal exactly at T_A allowed
    early = snaps_rows([(T2 + 1, "alert"), (T2 + 9_999, "normal"), (exp, "normal"), *hold_tail(exp)])
    assert not sc.analyse(keys(), 2, early, "normal")["checks"]["G3a_held_until_TA"]   # 1 ms before T_A: premature
    none = snaps_rows([(exp, "normal"), *hold_tail(exp)])
    assert not sc.analyse(keys(), 2, none, "normal")["checks"]["G3a_held_until_TA"]    # no snapshot in the window


def test_boundary_expiry_after_L_MON():
    exp = T2 + 10_250
    on = snaps_rows([(T2 + 2_000, "alert"), (T2 + 10_100, "alert"), (exp, "normal"), *hold_tail(exp)])
    assert sc.analyse(keys(), 2, on, "normal")["pass"]                                 # alert inside L_MON is allowed
    late = snaps_rows([(T2 + 2_000, "alert"), (exp, "alert"), (exp + 1, "normal"), *hold_tail(exp + 1)])
    assert not sc.analyse(keys(), 2, late, "normal")["checks"]["G3b_expired_at_timer"]


def test_boundary_hold_coverage_and_relapse():
    exp = T2 + 10_250
    short = snaps_rows([(T2 + 2_000, "alert"), (exp, "normal"), (exp + 14_999, "normal")])
    assert not sc.analyse(keys(), 2, short, "normal")["checks"]["G4_stays_normal_15s"]
    full = snaps_rows([(T2 + 2_000, "alert"), (exp, "normal"), (exp + 15_000, "normal")])
    assert sc.analyse(keys(), 2, full, "normal")["checks"]["G4_stays_normal_15s"]
    relapse = snaps_rows([(T2 + 2_000, "alert"), (exp, "normal"), (exp + 7_000, "alert"), (exp + 15_000, "normal")])
    assert not sc.analyse(keys(), 2, relapse, "normal")["checks"]["G4_stays_normal_15s"]


def test_boundary_observation_allowance():
    exp = T2 + 10_250
    pts = [(T2 + 2_000, "alert"), (exp, "normal"), *hold_tail(exp)]
    lag_ok = sc.A_OBS - (exp - T2) / 1000                      # first 'normal' seen exactly at A_OBS
    r = sc.analyse(keys(), 2, snaps_rows(pts, seen_lag=lag_ok), "normal")
    assert r["checks"]["G3c_backend_normal_within_A_OBS"] and r["info"]["original_15s"]["result"] is False
    r = sc.analyse(keys(), 2, snaps_rows(pts, seen_lag=lag_ok + 0.02), "normal")
    assert not r["checks"]["G3c_backend_normal_within_A_OBS"] and not r["pass"]
    r = sc.analyse(keys(), 2, snaps_rows(pts, seen_lag=15.0 - (exp - T2) / 1000), "normal")
    assert r["info"]["original_15s"]["result"] is True                                 # 15.0 s exactly: original met


def test_key_and_event_counts():
    rows = run_device(correct)
    assert not sc.analyse(keys()[:1], 1, rows, "normal")["pass"]
    assert not sc.analyse(keys((BASE + 101.0, "DOWN", 101_000)), 2, rows, "normal")["checks"]["G1_two_up_no_other_key"]
    assert not sc.analyse(keys(), 3, rows, "normal")["checks"]["G2_two_test_alarm_events"]
    assert not sc.analyse(keys(), 2, rows, "alert")["checks"]["G5_operator_lcd_normal"]


def test_read_status_is_read_only_and_tolerates_missing_db(tmp_path):
    assert sc.read_status(str(tmp_path / "missing.sqlite3")) is None
    db = tmp_path / "m.sqlite3"
    with sqlite3.connect(db) as c:
        c.execute("CREATE TABLE devices (device_id TEXT, last_seen_ms INT, last_uptime_ms INT, last_status_json TEXT)")
        c.execute("INSERT INTO devices VALUES ('rtspark-01', 5, 1234, ?)", (json.dumps({"state": "alert"}),))
    before = db.read_bytes()
    assert sc.read_status(str(db)) == {"device_id": "rtspark-01", "last_seen_ms": 5, "uptime_ms": 1234, "state": "alert"}
    assert db.read_bytes() == before


def test_phase_sweep_documents_the_original_rule_inconsistency():
    """Correct device, median timing (report 5.225 s, post 0.216 s), every report phase in 25 ms steps: the revised
    rule passes everywhere; the original 15 s comparison fails for some phases although the device is correct."""
    res = [sc.analyse(keys(), 2, run_device(correct, phase=ph, period=5225, post=0.216), "normal") for ph in range(0, 5225, 25)]
    assert all(r["pass"] for r in res)
    missed = sum(1 for r in res if r["info"]["original_15s"]["result"] is False)
    assert 0 < missed < len(res)
    assert missed == 17 and len(res) == 209                       # 8.1 % (value quoted in docs/hardware/hw06_g_h_retest.md)


def test_interfering_alarm_starts_make_g_not_evaluable():
    lines = ["[ 1] #EVT,seq=15,t=63186,type=rh_high,state=start,value=87.15,conf=0.000,ref=0",
             "[ 2] #EVT,seq=16,t=70000,type=test_alarm,state=point,value=1.00,conf=0.000,ref=0",
             "[ 3] #EVT,seq=17,t=71000,type=obstruction,state=start,value=900.00,conf=0.000,ref=0",
             "[ 4] #EVT,seq=18,t=72000,type=rh_high,state=end,value=81.00,conf=0.000,ref=0",
             "[ 5] #EVT,seq=19,t=73000,type=device_moved,state=point,value=20.00,conf=0.000,ref=0",
             "[ 6] #EVT,seq=20,t=74000,type=light_change,state=point,value=60.00,conf=0.000,ref=0"]
    got = sc.interfering(lines)
    assert [g.split("type=")[1].split(",")[0] for g in got] == ["rh_high", "obstruction"]
    assert sc.interfering(lines[1:2] + lines[3:]) == []


# ---- G criteria revision 3: device trace (#ALM) ------------------------------------------------------------------
K = [(1.0, "UP", 100_000), (4.0, "UP", 103_000)]


def test_trace_correct_device_passes_even_with_humidity_alarm():
    alm = [(90_000, 0, 1), (100_002, 1, 1), (113_100, 0, 1)]          # env (rh_high) active throughout
    r = sc.analyse_trace(K, 2, alm, t_last_dev=140_000)
    assert r["pass"], r
    assert r["info"]["expiry_after_2nd_press_ms"] == 10_100 and r["info"]["env_active_during"]


def test_trace_hw03_latch_fails():
    alm = [(100_002, 1, 0), (103_002, 2, 0)]                          # count leak: 2 conditions, never cleared
    r = sc.analyse_trace(K, 2, alm, t_last_dev=140_000)
    assert not r["checks"]["T3a_one_condition_held"] and not r["checks"]["T3b_expired_at_timer"]


def test_trace_boundaries():
    ok = lambda z: sc.analyse_trace(K, 2, [(100_002, 1, 0), (z, 0, 0)], t_last_dev=z + 15_000)  # noqa: E731
    assert ok(113_000)["checks"]["T3b_expired_at_timer"]                # exactly t2 + 10 s
    assert ok(113_250)["checks"]["T3b_expired_at_timer"]                # t2 + 10 s + L_MON
    assert not ok(113_251)["checks"]["T3b_expired_at_timer"]
    early = sc.analyse_trace(K, 2, [(100_002, 1, 0), (110_000, 0, 0)], t_last_dev=140_000)
    assert not early["checks"]["T3a_one_condition_held"]                 # expired on the 1st press's timer
    relapse = sc.analyse_trace(K, 2, [(100_002, 1, 0), (113_100, 0, 0), (120_000, 1, 0), (123_000, 0, 0)], 140_000)
    assert not relapse["checks"]["T4_stays_expired_15s"]
    short = sc.analyse_trace(K, 2, [(100_002, 1, 0), (113_100, 0, 0)], t_last_dev=128_099)
    assert not short["checks"]["T4_stays_expired_15s"]                  # trace does not cover the 15 s hold
    assert not sc.analyse_trace(K[:1], 1, [(100_002, 1, 0)], 140_000)["pass"]
