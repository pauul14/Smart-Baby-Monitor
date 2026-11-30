"""Controlled light-change check (requirement R8 / E3 light part). Reads the ONE session capture log only; it never
uploads, resets or writes to the board. The firmware is unchanged: the AP3216C ambient-light value is reported in
`#READ ... lux=` every 5 s, and `light_change` point events are logged when the light crosses the documented
hysteresis thresholds for 10 s (bright >= 50 lux, dark <= 10 lux; CFG_LIGHT_BRIGHT_LUX / CFG_LIGHT_DARK_LUX /
CFG_LIGHT_DWELL_MS in src/app/app.h; task_monitor.c:94-95; informational, no alarm). The `#EVT` line carries the lux
value at the transition, so value >= 50 = "bright" and value <= 10 = "dark".

Phases (operator cued): base 20 s (room as it is) -> bright 25 s (phone flashlight ON, held 10-15 cm above the
AP3216C window, NOT touching or covering it, so the proximity sensor is not triggered) -> dark 25 s (flashlight OFF,
phone away; if the base reading was above 10 lux, the room light is switched off for this phase).
Checks: L1 >= 2 readings in base; L2 max lux >= 50 in bright; L3 a light_change event with value >= 50 during bright
(+6 s); L4 min lux <= 10 in dark; L5 a light_change event with value <= 10 during dark (+6 s).
Informational: proximity per phase and any obstruction event (should be none).
Writes evidence/hardware/light_<session>/ (report.json, cues.jsonl, COMPLETE/INCOMPLETE).

Usage: python tools/hw/light_check.py --session <S>l --log <session serial.log> [--expect-build "..."]
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

BRIGHT_LUX, DARK_LUX, EVENT_GRACE_S = 50.0, 10.0, 6.0
PHASE_S = {"base": 20.0, "bright": 25.0, "dark": 25.0}
READ = re.compile(r"#READ,t=\d+,.*?lux=([\d.]+),ql=(\w+),prox=(\d+)")
LIGHT_EVT = re.compile(r"#EVT,.*type=light_change,state=point,value=([\d.]+)")
OBSTR = re.compile(r"#EVT,.*type=obstruction,state=start")


def analyse(phases: dict[str, dict], lines: list[tuple[float, str]]) -> dict:
    """phases[name] = {'t0': host s, 't1': host s}; lines = [(host t, log line)] covering all phases (+ grace)."""
    out: dict = {"phases": {}}
    for name, ph in phases.items():
        reads = [(t, m) for t, l in lines if ph["t0"] <= t <= ph["t1"] and (m := READ.search(l))]
        lux = [float(m.group(1)) for _, m in reads if m.group(2) == "ok"]
        prox = [int(m.group(3)) for _, m in reads]
        ev = [float(m.group(1)) for t, l in lines
              if ph["t0"] <= t <= ph["t1"] + EVENT_GRACE_S and (m := LIGHT_EVT.search(l))]
        out["phases"][name] = {"readings": len(lux), "lux_min": min(lux) if lux else None,
                               "lux_max": max(lux) if lux else None, "prox_max": max(prox) if prox else None,
                               "light_events": ev,
                               "obstruction_starts": sum(1 for t, l in lines if ph["t0"] <= t <= ph["t1"] and OBSTR.search(l))}
    p = out["phases"]
    b, br, dk = p.get("base", {}), p.get("bright", {}), p.get("dark", {})
    chk = {
        "L1_base_readings": (b.get("readings") or 0) >= 2,
        "L2_bright_lux_ge_50": br.get("lux_max") is not None and br["lux_max"] >= BRIGHT_LUX,
        "L3_bright_event": any(v >= BRIGHT_LUX for v in br.get("light_events", [])),
        "L4_dark_lux_le_10": dk.get("lux_min") is not None and dk["lux_min"] <= DARK_LUX,
        "L5_dark_event": any(v <= DARK_LUX for v in dk.get("light_events", [])),
    }
    out["checks"], out["pass"] = chk, all(chk.values())
    return out


def main() -> int:
    from session_common import LogTail, Session, require_identity

    ap = argparse.ArgumentParser()
    ap.add_argument("--session", required=True)
    ap.add_argument("--log", required=True)
    ap.add_argument("--expect-build", default=None)
    a = ap.parse_args()
    log = LogTail(pathlib.Path(a.log))
    want = {"fw": "bm-main", "model": "cry-a021629081", "thr": 0.94, "buz": "muted"}
    if a.expect_build:
        want["build"] = a.expect_build
    ident = require_identity(log, time.time() - 30, want)
    ses = Session(a.session, "light")
    phases: dict[str, dict] = {}
    ses.cue("BASE: leave the room light as it is; nothing near the board for 20 s. Press Enter to start.", ask=True)
    t = time.time(); time.sleep(PHASE_S["base"]); phases["base"] = {"t0": t, "t1": time.time()}
    base = [float(m.group(1)) for l in log.since(t, "#READ") if (m := READ.search(l))]
    room_bright = bool(base) and max(base) > DARK_LUX
    ses.cue("BRIGHT: switch the phone flashlight ON and hold it 10-15 cm above the AP3216C window (do not touch or "
            "cover it). Press Enter as soon as it shines, keep it there for 25 s.", ask=True)
    t = time.time(); time.sleep(PHASE_S["bright"]); phases["bright"] = {"t0": t, "t1": time.time()}
    ses.cue("DARK: switch the flashlight OFF and move the phone away" +
            (" AND switch the room light OFF (base reading was above 10 lux)" if room_bright else "") +
            ". Press Enter, then keep it dark for 25 s.", ask=True)
    t = time.time(); time.sleep(PHASE_S["dark"]); phases["dark"] = {"t0": t, "t1": time.time()}
    time.sleep(EVENT_GRACE_S)
    lines = [x for x in log.since_t(phases["base"]["t0"], "#")]
    res = analyse(phases, lines)
    rec = {"identity": ident, "room_light_switched_off_for_dark": room_bright, **res}
    (ses.dir / "report.json").write_text(json.dumps(rec, indent=2) + "\n")
    for k, v in res["checks"].items():
        print(f"{k}: {'PASS' if v else 'FAIL'}")
    print(json.dumps(res["phases"]))
    print(">>> You may switch the room light back on.")
    return 0 if ses.finish(required=0, extra={"checks": res["checks"]}, ok=res["pass"]) else 1


if __name__ == "__main__":
    sys.exit(main())
