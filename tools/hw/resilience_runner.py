"""Connectivity-resilience runner - runs LOCALLY in the user's own VS Code terminal and needs no
internet or AI connection (switching the router off disconnects the laptop too).

--scenario wifi    : actual loss and restoration of the BOARD's Wi-Fi association. Method: the user
                     switches the home router's Wi-Fi radio (or router power) OFF for --outage-s seconds,
                     then ON. The laptop also loses Wi-Fi; the backend keeps running locally.
--scenario backend : separate failure - the laptop backend is stopped (Ctrl+C in its terminal) while
                     Wi-Fi stays up, then restarted.

Checks (all recorded; COMPLETE.json only if every required check passes):
  R1 baseline: #ID net=1 and a successful upload (#TEL ok=1) in the last 15 s
  R2 device detects the outage (#NET,link=down or #TEL ok=0) within 60 s
  R3 local monitoring continues during the outage (#WIN and #READ keep arriving)
  R4 local alarm during the outage: operator presses UP -> #EVT test_alarm logged on the device
  R5 recovery: #NET,link=up (and a wifi_restored event) within 240 s after restoration
  R6 post-recovery delivery: the outage-time test_alarm event reaches the backend database with a
     captured_at inside the outage window (read-only query)
  R7 (wifi) the laptop still has the provisioned server IP after recovery (else STOP: re-provision)
Writes evidence/hardware/resilience_<scenario>_<session>/ (report.json, cues.jsonl, COMPLETE/INCOMPLETE).

Usage (from the project root, in a VS Code terminal):
  .venv\\Scripts\\python tools\\hw\\resilience_runner.py --scenario wifi --session R1 --log <session serial.log> --server-ip 192.168.0.104
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import socket
import sqlite3
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from session_common import ROOT, LogTail, Session, require_identity  # noqa: E402


def local_ips() -> set[str]:
    try:
        return {a[4][0] for a in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)}
    except OSError:
        return set()


def wait_for(fn, timeout_s, step=1.0):
    end = time.time() + timeout_s
    while time.time() < end:
        v = fn()
        if v:
            return v
        time.sleep(step)
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", choices=["wifi", "backend"], required=True)
    ap.add_argument("--session", required=True)
    ap.add_argument("--log", required=True)
    ap.add_argument("--server-ip", required=True)
    ap.add_argument("--outage-s", type=int, default=150)
    ap.add_argument("--db", default=str(ROOT / "backend" / "data" / "monitor.sqlite3"))
    a = ap.parse_args()
    log = LogTail(pathlib.Path(a.log))
    ident = require_identity(log, time.time() - 30, {"fw": "bm-main", "net": 1})
    ses = Session(a.session, f"resilience_{a.scenario}")
    chk, info = {}, {"identity": ident, "scenario": a.scenario}
    t_start = time.time()
    chk["R1_baseline_upload_ok"] = bool(wait_for(lambda: [l for l in log.since(time.time() - 15, "#TEL") if "ok=1" in l], 20))
    if not chk["R1_baseline_upload_ok"]:
        ses.finish(required=0, extra={"checks": chk, **info}, ok=False)
        print("STOP: no successful upload before the outage")
        return 1
    if a.scenario == "wifi":
        ses.cue("Switch the ROUTER's Wi-Fi OFF now (radio button or unplug the router's power). "
                "This laptop will also lose Wi-Fi - that is expected. Press Enter once it is off.", ask=True)
    else:
        ses.cue("Stop the BACKEND now: click its terminal and press Ctrl+C. Leave the router ON. "
                "Press Enter once the backend has stopped.", ask=True)
    t_off = time.time()
    down = wait_for(lambda: [l for l in log.since(t_off, "#NET") if "link=down" in l] or
                    [l for l in log.since(t_off, "#TEL") if "ok=0" in l], 60)
    chk["R2_outage_detected"] = bool(down)
    info["detect_s"] = round(time.time() - t_off, 1) if down else None
    ses.cue("Press UP once on the board now (local test alarm during the outage), check LCD ALERT / red LED (buzzer muted unless announced), "
            "then press DOWN. Press Enter here when done.", ask=True)
    alarm = wait_for(lambda: [l for l in log.since(t_off, "#EVT") if "type=test_alarm" in l], 15)
    chk["R4_local_alarm_during_outage"] = bool(alarm)
    rest = a.outage_s - (time.time() - t_off)
    if rest > 0:
        print(f"keeping the outage for another {rest:.0f} s ...")
        time.sleep(rest)
    chk["R3_local_monitoring_continued"] = len(log.since(t_off, "#WIN")) >= (a.outage_s // 2) and \
        len(log.since(t_off, "#READ")) >= a.outage_s // 10
    if a.scenario == "wifi":
        ses.cue("Switch the ROUTER's Wi-Fi ON again now. Press Enter once it is on.", ask=True)
    else:
        ses.cue("Restart the BACKEND now in its terminal (same command as before). Press Enter once it runs.", ask=True)
    t_on = time.time()
    up = wait_for(lambda: [l for l in log.since(t_on, "#NET") if "link=up" in l], 240)
    chk["R5_recovered"] = bool(up)
    info["recover_s"] = round(time.time() - t_on, 1) if up else None
    info["wifi_restored_event"] = bool(log.since(t_on, "type=wifi_restored"))
    m = re.search(r"value=([\d.]+)", alarm[0]) if alarm else None
    n = int(float(m.group(1))) if m else None
    uri = f"file:{pathlib.Path(a.db).as_posix()}?mode=ro"

    def delivered():
        if n is None:
            return None
        try:
            with sqlite3.connect(uri, uri=True) as c:
                return c.execute("SELECT captured_at_ms, received_at_ms FROM events WHERE type='test_alarm' AND value=? "
                                 "AND captured_at_ms BETWEEN ? AND ?", (n, int(t_off * 1000) - 5000,
                                                                        int(t_on * 1000))).fetchone()
        except sqlite3.Error:
            return None
    row = wait_for(delivered, 120, step=2.0)
    chk["R6_outage_event_delivered_after_recovery"] = bool(row)
    if row:
        info["outage_event_captured_ms"], info["outage_event_received_ms"] = row
    if a.scenario == "wifi":
        chk["R7_laptop_ip_unchanged"] = a.server_ip in local_ips()
    info["timeline_utc_epoch"] = {"start": t_start, "off": t_off, "on": t_on}
    (ses.dir / "report.json").write_text(json.dumps({"checks": chk, **info}, indent=2) + "\n")
    for k, v in chk.items():
        print(f"{k}: {'PASS' if v else 'FAIL'}")
    return 0 if ses.finish(required=0, extra={"checks": chk}, ok=all(chk.values())) else 1


if __name__ == "__main__":
    sys.exit(main())
