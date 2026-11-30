"""Evaluate a board-proof serial capture (env:proof firmware).

Pass criteria (defined for the proof; not from the PDF):
  P1 a #BOOT line from fw=bm-proof (or, if the boot banner was missed, >= 1 #PROOF line)
  P2 #CLOCK sysclk=168000000 and hse_ok=1 (hse_ok=0 is reported as a WARN, not hidden)
  P3 >= 10 #PROOF reports, uptime strictly increasing (no unexpected restart)
  P4 blink period min/max within 500 ms +/- 2 ms (one 1 ms tick of release jitter
     plus measurement granularity), late_us_max <= 2000 us, while load bursts run
  P5 load_bursts increasing (the low-priority task really ran, so preemption was exercised)
  P6 stack high-water marks > 32 words for every task; heap_min > 0
  P7 no #FATAL line
The blink LED itself is confirmed visually by the operator (recorded separately).

Usage: python tools/hw/check_proof_log.py <serial.log> [--json out.json]
"""
from __future__ import annotations

import argparse
import json
import re
import sys

KV = re.compile(r"(\w+)=([^,\s]+)")


def parse(path):
    boots, clocks, proofs, fatals, mcus, truncated = [], [], [], [], [], []
    for raw in open(path, encoding="utf-8", errors="replace"):
        if raw.startswith("#"):
            continue
        line = raw.split("\t", 1)[-1]
        if line.rstrip().endswith("~"):
            truncated.append(line.strip()[:60])
        if "#FATAL" in line:
            fatals.append(line.strip())
        for tag, sink in (("#BOOT,", boots), ("#CLOCK,", clocks), ("#PROOF,", proofs), ("#MCU,", mcus)):
            if tag in line:
                sink.append(dict(KV.findall(line.split(tag, 1)[1])))
    return boots, clocks, proofs, fatals, mcus, truncated


def evaluate(path):
    boots, clocks, proofs, fatals, mcus, truncated = parse(path)
    r = {"boots": boots, "clock": clocks[-1] if clocks else None, "mcu": mcus[-1] if mcus else None,
         "reports": len(proofs), "fatal": fatals, "checks": {}}
    c = r["checks"]
    c["P1_boot_or_reports"] = bool([b for b in boots if b.get("fw") == "bm-proof"]) or len(proofs) >= 1
    if clocks:
        c["P2_sysclk_168MHz"] = clocks[-1].get("sysclk") == "168000000"
        r["hse_warn"] = clocks[-1].get("hse_ok") != "1"
    else:
        c["P2_sysclk_168MHz"] = None  # banner not captured: unknown, not pass
    ints = [{k: int(v) for k, v in p.items() if v.isdigit()} for p in proofs]
    up = [p.get("uptime_ms", 0) for p in ints]
    c["P3_reports_and_no_restart"] = len(ints) >= 10 and all(b > a for a, b in zip(up, up[1:]))
    if ints:
        last = ints[-1]
        r["last"] = last
        c["P4_period_within_2ms"] = (498000 <= last.get("period_us_min", 0) and last.get("period_us_max", 10**9) <= 502000
                                     and last.get("late_us_max", 10**9) <= 2000)
        bursts = [p.get("load_bursts", 0) for p in ints]
        c["P5_load_task_ran"] = bursts[-1] > bursts[0] if len(bursts) > 1 else False
        c["P6_stack_heap_margin"] = (min(last.get("hwm_blink", 0), last.get("hwm_report", 0), last.get("hwm_load", 0)) > 32
                                     and last.get("heap_min", 0) > 0)
    c["P7_no_fatal"] = not fatals
    c["P8_no_truncated_lines"] = not truncated
    r["truncated_lines"] = len(truncated)
    r["pass"] = all(v is True for v in c.values())
    return r


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("log")
    ap.add_argument("--json")
    a = ap.parse_args()
    r = evaluate(a.log)
    for k, v in r["checks"].items():
        print(f"{k}: {'PASS' if v is True else ('UNKNOWN' if v is None else 'FAIL')}")
    if r.get("hse_warn"):
        print("WARN: hse_ok=0 (running from HSI fallback)")
    if r.get("last"):
        print("last report:", r["last"])
    print("OVERALL:", "PASS" if r["pass"] else "FAIL/INCOMPLETE")
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(r, f, indent=2)
    return 0 if r["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
