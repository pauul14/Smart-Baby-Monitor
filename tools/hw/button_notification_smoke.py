"""Test-alarm / button-to-notification SMOKE check for initial integration (HW-03). NOT the formal
crying-to-notification evidence: the formal >= 10 trials run with the frozen model inside
tools/hw/evaluate_acoustic.py (playback -> detection -> backend -> phone).

One or two trials: operator presses UP -> device test_alarm event (value = device test number) ->
backend alert kind "test" ("Test trial N") -> phone notification + delivery receipt -> operator
acknowledges in the app -> device logs "#ACK,remote" (alarm cleared; buzzer stops if it was unmuted). Each step is recorded with
its own pass/fail; failures are preserved. Reads the board console from the session capture file
and the backend database read-only.

Usage: python tools/hw/button_notification_smoke.py --session S1 --log <serial.log> [--trials 1]
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sqlite3
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from session_common import ROOT, LogTail, Session, require_identity  # noqa: E402


def wait_for(fn, timeout_s, step=0.5):
    end = time.time() + timeout_s
    while time.time() < end:
        v = fn()
        if v:
            return v
        time.sleep(step)
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--session", required=True)
    ap.add_argument("--log", required=True)
    ap.add_argument("--trials", type=int, default=1)
    ap.add_argument("--db", default=str(ROOT / "backend" / "data" / "monitor.sqlite3"))
    a = ap.parse_args()
    log = LogTail(pathlib.Path(a.log))
    ident = require_identity(log, time.time() - 30, {"fw": "bm-main", "net": 1})
    ses = Session(a.session, "smoke")
    (ses.dir / "identity.json").write_text(json.dumps(ident, indent=2) + "\n")
    uri = f"file:{pathlib.Path(a.db).as_posix()}?mode=ro"

    def q(sql, args):
        with sqlite3.connect(uri, uri=True) as c:
            c.row_factory = sqlite3.Row
            r = c.execute(sql, args).fetchone()
            return dict(r) if r else None

    results = []
    for i in range(1, a.trials + 1):
        t0 = time.time()
        ses.cue(f"SMOKE {i}: press UP once on the board (test alarm: LCD ALERT + red LED; the buzzer sounds only if it was unmuted for an announced test). Press Enter here after pressing.", ask=True)
        ev = wait_for(lambda: [l for l in log.since(t0, "#EVT") if "type=test_alarm" in l], 10)
        r = {"trial": i, "device_event": bool(ev), "backend_alert": False, "phone_receipt": False,
             "app_ack_reached_device": False, "latency_ms": None}
        if ev:
            n = int(float(re.search(r"value=([\d.]+)", ev[0]).group(1)))
            al = wait_for(lambda: q("SELECT id, created_at_ms FROM alerts WHERE kind='test' AND body LIKE ? "
                                     "ORDER BY id DESC LIMIT 1", (f"Test trial {n} %",)), 30)
            r["backend_alert"] = bool(al)
            if al:
                rec = wait_for(lambda: q("SELECT * FROM deliveries WHERE alert_id=?", (al["id"],)), 60)
                r["phone_receipt"] = bool(rec)
                if rec:
                    r["latency_ms"] = rec["notified_at_client_ms"] - (rec["client_offset_ms"] or 0) - int(t0 * 1000)
                ses.cue("Tap 'Acknowledge' on the phone notification now. Press Enter after tapping.", ask=True)
                r["app_ack_reached_device"] = bool(wait_for(lambda: log.since(t0, "#ACK,remote"), 20))
        (ses.accept if all(v for k, v in r.items() if k in ("device_event", "backend_alert", "phone_receipt",
                                                            "app_ack_reached_device")) else
         lambda x: ses.reject(x, "smoke step failed"))(r)
        results.append(r)
        print(json.dumps(r))
    (ses.dir / "smoke.json").write_text(json.dumps({"label": "test-alarm/button-to-notification smoke check "
                                                    "(not formal crying evidence)", "trials": results}, indent=2) + "\n")
    return 0 if ses.finish(required=a.trials) else 1


if __name__ == "__main__":
    sys.exit(main())
