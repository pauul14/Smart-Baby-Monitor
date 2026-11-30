"""Step G (finding F5: the TEST alarm latched ALERT). Reads the ONE session capture log and the backend database
READ-ONLY; never uploads, resets or writes to the board. Firmware unchanged.

F5 functional requirement (device clock, transport-independent): two UP presses leave ONE test condition that
expires T_A after the LAST press. Observation (host clock): the backend shows 'normal' within a derived allowance.
Every telemetry snapshot carries the device uptime (`uptime_ms`, same FreeRTOS 1 kHz tick as `#KEY ... t=`), and the
backend stores it with the snapshot's state (devices.last_uptime_ms / last_status_json), so the expiry is bracketed
on the device clock without any network or sampling latency.

Timing chain (firmware: task_monitor.c, task_net.c, app.h; data: evidence/offline/g3_timing/g3_timing_stats.json):
  T_A    10.000 s  CFG_TEST_ALARM_MS: test_until = press tick + 10000 (task_monitor.c:159)
  L_MON   0.250 s  expiry check once per monitor loop: queue wait <= 100 ms (task_monitor.c:207) + loop work and
                   mutex waits (not instrumented; 150 ms margin)
  W_MAX   9.565 s  wait for the next status snapshot: 5000 ms service loop + JSON build + the PREVIOUS post's duration
                   (task_net.c:38-48); max of 443 consecutive successful report intervals in HW-04+HW-05
  D_MAX   4.515 s  snapshot -> backend database write = one successful post's duration; slowest successful post
                   implied by that interval (9.565 - 5.050 s); #NETSTAT median 0.216 s
  S_MAX   0.550 s  checker database poll period 0.5 s + read (<= 50 ms)
  A_OBS = T_A + L_MON + W_MAX + D_MAX + S_MAX = 24.88 s (declared 2026-11-19 before HW-06; not fitted to G data:
          no G run exists on this image)

Checks (all must PASS):
  G0  precondition, else NOT EVALUABLE (no key press requested): backend status 'normal' and fresh (<= 15 s) for 30 s
  G1  exactly two #KEY,UP and no other #KEY
  G2  exactly two test_alarm events
  G3a held (functional): every snapshot with device uptime in [t2, t2 + T_A) is 'alert' (at least one) - the 2nd
      press re-armed the timer; an expiry at the first press's timer would show 'normal' here
  G3b expired (functional): the first snapshot with uptime >= t2 + T_A + L_MON is 'normal' (nothing latched)
  G3c observed (end-to-end): backend 'normal' at host time <= t2_host + A_OBS
  G4  stays normal: every snapshot with uptime in [t2 + T_A + L_MON, +15 s] is 'normal', with coverage >= 15 s
  G5  the operator reads NORMAL on LCD page 1 after the wait
  Validity (HW-07): G0 starts only after >= 90 s board uptime (bounded wait <= 100 s; room alarms need a 60 s dwell
  after power-on). If any other alarm STARTS during G (temp/rh/obstruction/sensor/audio/cry), the run is NOT
  EVALUABLE (exit 3), not a FAIL - the state would be 'alert' for a reason unrelated to F5.
Reported SEPARATELY, not part of PASS: the original HW-04/HW-05 rule "backend normal <= 15 s after the 2nd press"
(original_15s), which is inconsistent with the 10 s alarm + up-to-5.3 s report wait (see docs/hardware/hw06_g_h_retest.md).
Writes evidence/hardware/stuck_<session>/ (report.json, status_samples.json, cues.jsonl, COMPLETE/INCOMPLETE).

Usage: python tools/hw/stuck_alert_check.py --session <S>g --log <session serial.log> [--expect-build "..."]
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sqlite3
import sys
import threading
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
ROOT = pathlib.Path(__file__).resolve().parents[2]

T_A, L_MON, W_MAX, D_MAX, S_MAX = 10.0, 0.25, 9.565, 4.515, 0.55
A_OBS = round(T_A + L_MON + W_MAX + D_MAX + S_MAX, 3)          # 24.88 s
ORIGINAL_S = 15.0
PRE_S, FRESH_S, HOLD_S = 30.0, 15.0, 15.0
KEY = re.compile(r"#KEY,(\w+),t=(\d+)")
# a room/sensor alarm that STARTS during G keeps the state 'alert' for reasons unrelated to F5 -> NOT EVALUABLE
INTERFERING = re.compile(r"#EVT,.*type=(temp_high|temp_low|rh_high|rh_low|obstruction|sensor_fault|audio_fault|cry),"
                         r"state=start")
SETTLE_MS, SETTLE_WAIT_S = 90_000, 100.0     # room alarms need 60 s dwell after power-on (CFG_ENV_DWELL_MS)
UPTIME = re.compile(r"#HEALTH,uptime_ms=(\d+)")


def interfering(lines: list[str]) -> list[str]:
    """Start events of alarms other than TEST seen during the check window."""
    return [l for l in lines if INTERFERING.search(l)]


def read_status(db: str) -> dict | None:
    """Latest device row (read-only): state, last_seen_ms (host receive), uptime_ms (device snapshot)."""
    try:
        with sqlite3.connect(f"file:{pathlib.Path(db).as_posix()}?mode=ro", uri=True) as c:
            r = c.execute("SELECT device_id, last_seen_ms, last_uptime_ms, last_status_json FROM devices "
                          "ORDER BY last_seen_ms DESC LIMIT 1").fetchone()
    except sqlite3.Error:
        return None
    if not r:
        return None
    st = json.loads(r[3]) if r[3] else {}
    return {"device_id": r[0], "last_seen_ms": r[1], "uptime_ms": r[2], "state": st.get("state")}


def precondition(samples: list[dict]) -> tuple[bool, str]:
    """samples: [{'t': host epoch s, 'state':..., 'last_seen_ms':...}] over PRE_S seconds."""
    if not samples or samples[-1]["t"] - samples[0]["t"] < PRE_S - 1:
        return False, "backend status not sampled for 30 s"
    bad = [s for s in samples if s.get("state") != "normal"]
    if bad:
        return False, f"device state '{bad[-1].get('state')}' (a room alarm is active) - G not evaluable"
    stale = [s for s in samples if s.get("last_seen_ms") is None or s["t"] * 1000 - s["last_seen_ms"] > FRESH_S * 1000]
    if stale:
        return False, "backend status is stale (no telemetry for > 15 s)"
    return True, "ok"


def snapshots(samples: list[dict]) -> list[dict]:
    """Distinct telemetry snapshots (by device uptime) with the host time they were first seen in the database."""
    seen: dict[int, dict] = {}
    for s in samples:
        u = s.get("uptime_ms")
        if u is not None and u not in seen:
            seen[u] = {"uptime_ms": u, "state": s.get("state"), "t_seen": s["t"]}
    return sorted(seen.values(), key=lambda x: x["uptime_ms"])


def analyse(keys: list[tuple[float, str, int]], test_events: int, samples: list[dict], operator_lcd: str) -> dict:
    """keys: [(host t, name, device t ms)] after the cue; samples: backend rows sampled after the cue."""
    ups = [(th, td) for th, k, td in keys if k == "UP"]
    chk = {"G1_two_up_no_other_key": len(ups) == 2 and len(keys) == 2,
           "G2_two_test_alarm_events": test_events == 2}
    snaps = snapshots(samples)
    info: dict = {"A_OBS_s": A_OBS, "up_presses": len(ups), "keys": [k for _, k, _ in keys], "snapshots": len(snaps)}
    t2h, t2d = ups[1] if len(ups) >= 2 else (None, None)
    if t2d is None:
        for k in ("G3a_held_until_TA", "G3b_expired_at_timer", "G3c_backend_normal_within_A_OBS", "G4_stays_normal_15s"):
            chk[k] = False
        info["original_15s"] = None
    else:
        exp = t2d + (T_A + L_MON) * 1000
        held = [s for s in snaps if t2d <= s["uptime_ms"] < t2d + T_A * 1000]
        chk["G3a_held_until_TA"] = bool(held) and all(s["state"] == "alert" for s in held)
        after = [s for s in snaps if s["uptime_ms"] >= exp]
        chk["G3b_expired_at_timer"] = bool(after) and after[0]["state"] == "normal"
        hold = [s for s in after if s["uptime_ms"] <= exp + HOLD_S * 1000]
        chk["G4_stays_normal_15s"] = bool(hold) and all(s["state"] == "normal" for s in hold) and \
            any(s["uptime_ms"] >= exp + HOLD_S * 1000 for s in after)
        first_norm = next((s for s in snaps if s["uptime_ms"] > t2d and s["state"] == "normal"), None)
        dt_obs = None if first_norm is None else round(first_norm["t_seen"] - t2h, 2)
        chk["G3c_backend_normal_within_A_OBS"] = dt_obs is not None and dt_obs <= A_OBS
        last_alert = max((s["uptime_ms"] for s in snaps if s["state"] == "alert" and
                          (first_norm is None or s["uptime_ms"] < first_norm["uptime_ms"])), default=None)
        info.update({
            "expiry_bracket_device_s": None if first_norm is None else
            [None if last_alert is None else round((last_alert - t2d) / 1000, 3), round((first_norm["uptime_ms"] - t2d) / 1000, 3)],
            "backend_normal_after_2nd_press_host_s": dt_obs,
            "original_15s": {"rule": "backend normal <= 15 s after the 2nd press (HW-04/HW-05 text)",
                             "result": None if dt_obs is None else dt_obs <= ORIGINAL_S,
                             "note": "reported separately; not part of PASS (inconsistent with T_A + report wait)"},
        })
    chk["G5_operator_lcd_normal"] = (operator_lcd or "").strip().lower() == "normal"
    return {"checks": chk, "pass": all(chk.values()), "info": info}


# ---- G criteria revision 3 (HW-08 candidate image with BM_ALARM_TRACE): device-side test-condition trace ----------
ALM = re.compile(r"#ALM,t=(\d+),test=(\d+),env=(\d+),place=(\d+),cry=(\d+),fault=(\d+)")
T_A_MS, L_MON_MS, HOLD_MS = 10_000, 250, 15_000


def analyse_trace(keys: list[tuple[float, str, int]], test_events: int, alm: list[tuple[int, int, int]],
                  t_last_dev: int | None = None) -> dict:
    """keys: [(host t, name, device t ms)]; alm: [(device t ms, test count, env count)] = #ALM lines (logged on change).
    F5 on the device's own trace, independent of room alarms:
      T3a one condition, held: after the 1st UP the test count never exceeds 1, and it is never 0 between the 1st press
          and t2 + T_A (the 2nd press re-arms the 10 s timer);
      T3b expired at the timer: the first test=0 change after t2 lies in [t2 + T_A, t2 + T_A + L_MON];
      T4  stays expired: no test>=1 change within 15 s after that expiry, and the trace covers it."""
    ups = [td for _, k, td in keys if k == "UP"]
    chk = {"G1_two_up_no_other_key": len(ups) == 2 and len(keys) == 2,
           "G2_two_test_alarm_events": test_events == 2}
    info: dict = {"mode": "trace (G rev 3)", "up_device_ms": ups, "env_active_during": None}
    if len(ups) < 2:
        chk.update({"T3a_one_condition_held": False, "T3b_expired_at_timer": False, "T4_stays_expired_15s": False})
        return {"checks": chk, "pass": False, "info": info}
    t1, t2 = ups[0], ups[1]
    after1 = [(t, c) for t, c, _ in alm if t >= t1]
    chk["T3a_one_condition_held"] = bool(after1) and max(c for _, c in after1) == 1 and \
        not any(c == 0 for t, c in after1 if t < t2 + T_A_MS)
    zero = next(((t, c) for t, c in after1 if t >= t2 and c == 0), None)
    chk["T3b_expired_at_timer"] = zero is not None and t2 + T_A_MS <= zero[0] <= t2 + T_A_MS + L_MON_MS
    if zero is not None:
        later = [(t, c) for t, c in after1 if zero[0] < t <= zero[0] + HOLD_MS]
        covered = t_last_dev is not None and t_last_dev >= zero[0] + HOLD_MS
        chk["T4_stays_expired_15s"] = not any(c >= 1 for _, c in later) and covered
        info["expiry_after_2nd_press_ms"] = zero[0] - t2
    else:
        chk["T4_stays_expired_15s"] = False
    info["env_active_during"] = any(e > 0 for t, _, e in alm if t >= t1)
    return {"checks": chk, "pass": all(chk.values()), "info": info}


def main() -> int:
    from session_common import LogTail, Session, require_identity

    ap = argparse.ArgumentParser()
    ap.add_argument("--session", required=True)
    ap.add_argument("--log", required=True)
    ap.add_argument("--db", default=str(ROOT / "backend" / "data" / "monitor.sqlite3"))
    ap.add_argument("--expect-build", default=None)
    ap.add_argument("--expect-model", default="cry-a021629081")
    ap.add_argument("--expect-thr", type=float, default=0.94)
    ap.add_argument("--trace", action="store_true", help="G rev 3: judge F5 from the #ALM trace (BM_ALARM_TRACE image)")
    a = ap.parse_args()
    log = LogTail(pathlib.Path(a.log))
    want = {"fw": "bm-main", "model": a.expect_model, "thr": a.expect_thr, "buz": "muted", "net": 1}
    if a.expect_build:
        want["build"] = a.expect_build
    ident = require_identity(log, time.time() - 30, want)
    ses = Session(a.session, "stuck")

    def row() -> dict:
        s = read_status(a.db)
        return {"t": time.time(), **(s or {"state": None, "last_seen_ms": None, "uptime_ms": None})}

    end = time.time() + SETTLE_WAIT_S        # bounded: let the 60 s room-alarm dwell after power-on pass first
    while time.time() < end:
        ups = [int(m.group(1)) for l in log.since(time.time() - 30, "#HEALTH") if (m := UPTIME.search(l))]
        if ups and ups[-1] >= SETTLE_MS:
            break
        print("waiting for >= 90 s board uptime (room-alarm dwell) ...")
        time.sleep(5)
    if a.trace:
        return run_trace(a, log, ses, ident)
    print("G0: checking for 30 s that the device is NORMAL (no room alarm) ...")
    t_pre = time.time()
    pre, end = [], time.time() + PRE_S
    while time.time() < end:
        pre.append(row())
        time.sleep(0.5)
    ok, why = precondition(pre)
    rh = log.since(time.time() - 60, "#READ")
    info = {"identity": ident, "precondition": why, "last_read": rh[-1] if rh else None}
    if not ok:
        print(f"G NOT EVALUABLE: {why}. No key press needed.")
        (ses.dir / "status_samples.json").write_text(json.dumps({"pre": pre}, indent=1) + "\n")
        ses.finish(required=0, ok=False, extra={"not_evaluable": why, **info})
        return 3
    post: list[dict] = []
    stop = threading.Event()

    def sampler():                    # continuous backend sampling from the cue on (independent of the operator)
        while not stop.is_set():
            post.append(row())
            time.sleep(0.5)
    th = threading.Thread(target=sampler, daemon=True)
    t_cue = time.time()
    th.start()
    ses.cue("Press UP once, wait about 3 s, press UP once more. No other key. Take the photo of the ALERT screen, "
            "then press Enter here.", ask=True)

    def keys_since() -> list[tuple[float, str, int]]:
        out = []
        for tt, l in log.since_t(t_cue, "#KEY,"):
            m = KEY.search(l)
            if m:
                out.append((tt, m.group(1), int(m.group(2))))
        return out
    ups = [k for k in keys_since() if k[1] == "UP"]
    t_end = (ups[1][0] if len(ups) >= 2 else time.time()) + T_A + L_MON + HOLD_S + W_MAX + D_MAX + 1
    print(f"waiting until {max(0, t_end - time.time()):.0f} s from now (expiry + 15 s hold, observed on the backend) ...")
    while time.time() < t_end:
        time.sleep(0.5)
    lcd = ses.cue("Look at the LCD page 1 now. Type what the state field shows (normal / alert):", ask=True)
    stop.set()
    th.join(timeout=2)
    keys = keys_since()
    tests = len([l for tt, l in log.since_t(t_cue, "#EVT") if "type=test_alarm" in l])
    res = analyse(keys, tests, post, lcd)
    other = interfering(log.since(t_pre, "#EVT"))
    if other:
        res["pass"] = False
        res["not_evaluable"] = "another alarm started during G: " + "; ".join(o.split("] ", 1)[-1] for o in other)
        print("G NOT EVALUABLE:", res["not_evaluable"])
    (ses.dir / "status_samples.json").write_text(json.dumps({"pre": pre, "post": post}, indent=1) + "\n")
    (ses.dir / "report.json").write_text(json.dumps({**info, **res}, indent=2) + "\n")
    for k, v in res["checks"].items():
        print(f"{k}: {'PASS' if v else 'FAIL'}")
    print("original 15 s rule (reported separately):", json.dumps(res["info"].get("original_15s")))
    print(json.dumps({k: v for k, v in res["info"].items() if k != "original_15s"}))
    extra = {"checks": res["checks"], **res["info"]}
    if res.get("not_evaluable"):
        extra["not_evaluable"] = res["not_evaluable"]
        ses.finish(required=0, extra=extra, ok=False)
        return 3
    return 0 if ses.finish(required=0, extra=extra, ok=res["pass"]) else 1


WINT = re.compile(r"#WIN,t=(\d+)")


def run_trace(a, log, ses, ident) -> int:
    """G rev 3 runtime: no NORMAL precondition (room alarms may be active); the #ALM trace decides F5."""
    t_cue = time.time()
    ses.cue("Press UP once, wait about 3 s, press UP once more. No other key. Then press Enter here.", ask=True)

    def keys_since():
        return [(tt, m.group(1), int(m.group(2))) for tt, l in log.since_t(t_cue, "#KEY,") if (m := KEY.search(l))]
    ups = [k for k in keys_since() if k[1] == "UP"]
    t_end = (ups[1][0] if len(ups) >= 2 else time.time()) + (T_A_MS + L_MON_MS + HOLD_MS) / 1000 + 3
    print(f"waiting {max(0, t_end - time.time()):.0f} s for the expiry and the 15 s hold on the device trace ...")
    while time.time() < t_end:
        time.sleep(0.5)
    keys = keys_since()
    tests = len([l for tt, l in log.since_t(t_cue, "#EVT") if "type=test_alarm" in l])
    alm = [(int(m.group(1)), int(m.group(2)), int(m.group(3))) for l in log.since(t_cue - 5, "#ALM") if (m := ALM.search(l))]
    wins = [int(m.group(1)) for l in log.since(t_cue, "#WIN") if (m := WINT.search(l))]
    if not any(c >= 1 for _, c, _ in alm):
        why = "no #ALM test trace after the UP press - image without BM_ALARM_TRACE or trace not captured"
        ses.finish(required=0, ok=False, extra={"not_evaluable": why, "identity": ident})
        print("G NOT EVALUABLE:", why)
        return 3
    res = analyse_trace(keys, tests, alm, max(wins) if wins else None)
    (ses.dir / "report.json").write_text(json.dumps({"identity": ident, "alm": alm, **res}, indent=2) + "\n")
    for k, v in res["checks"].items():
        print(f"{k}: {'PASS' if v else 'FAIL'}")
    print(json.dumps(res["info"]))
    return 0 if ses.finish(required=0, extra={"checks": res["checks"], **res["info"]}, ok=res["pass"]) else 1


if __name__ == "__main__":
    sys.exit(main())
