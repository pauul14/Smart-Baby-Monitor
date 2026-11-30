"""Summarise a main-firmware serial capture (env:main) into checks + measurements.

Checks: boot line; sensors initialised; LCD ID; codec ACK + configuration + I2S;
cry windows at ~1/1.024 s with valid audio; no audio overruns after start-up;
#READ lines with quality per sensor; #HEALTH heap/stack margins; no #FATAL.
Also extracts the measured values (periods, latencies, stack HWM, heap) for the report.

Usage: python tools/hw/check_main_log.py <serial.log> [--json out.json]
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import sys

KV = re.compile(r"(\w+)=([^,\s]+)")


def lines(path):
    """Lines from the LAST main-firmware boot onwards: output of a previously installed image
    captured before the upload (e.g. HW-01 proof lines) is not part of this evaluation."""
    all_l = [raw.split("\t", 1)[-1].strip() for raw in open(path, encoding="utf-8", errors="replace")
             if not raw.startswith("#")]
    start = max((i for i, l in enumerate(all_l) if "#BOOT,fw=bm-main" in l), default=0)
    yield from all_l[start:]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("log")
    ap.add_argument("--json")
    a = ap.parse_args()
    tags: dict[str, list[dict]] = {}
    tasks: dict[str, dict] = {}
    fatal, truncated = [], 0
    for l in lines(a.log):
        if l.endswith("~"):
            truncated += 1
        m = re.search(r"#(\w+),(.*)$", l)
        if not m:
            continue
        tag, rest = m.group(1), m.group(2)
        if tag == "FATAL":
            fatal.append(l)
        if tag == "TASK":
            name = rest.split(",", 1)[0]
            tasks[name] = dict(KV.findall(rest))
            continue
        tags.setdefault(tag, []).append(dict(KV.findall(rest)))
    g = lambda t: tags.get(t, [])
    r = {"checks": {}, "measured": {}}
    c = r["checks"]
    c["boot"] = any(x.get("fw") == "bm-main" for x in g("BOOT"))
    s = g("SENS")[-1] if g("SENS") else {}
    c["imu_whoami_ok"] = s.get("whoami") in ("0xaf", "0xae") and s.get("cfg_ok") == "1"
    c["ap3216c_init"] = s.get("als") == "1"
    c["aht21_init"] = s.get("aht") == "1"
    lcd = g("LCD")[-1] if g("LCD") else {}
    c["lcd_id_81b3"] = lcd.get("id") == "0x81b3"
    au = g("AUDIO")[-1] if g("AUDIO") else {}
    c["codec_ack"] = au.get("codec_ack") == "1"
    c["codec_config_readback"] = au.get("codec_cfg") == "1"
    c["i2s_dma_started"] = au.get("i2s") == "1"
    r["measured"]["model"] = au.get("model")
    wins = g("WIN")
    ts = [int(w["t"]) for w in wins if "t" in w]
    if len(ts) > 5:
        d = [b - a for a, b in zip(ts, ts[1:])]
        r["measured"]["window_period_ms"] = {"median": statistics.median(d), "max": max(d), "n": len(d)}
        c["window_period_~1024ms"] = 1000 <= statistics.median(d) <= 1050
    us = [int(w["us"]) for w in wins if w.get("us", "0").isdigit() and int(w["us"]) > 0]
    if us:
        r["measured"]["window_proc_us"] = {"median": statistics.median(us), "max": max(us)}
    valid = [w.get("valid") == "1" for w in wins]
    c["audio_windows_valid_>=95pct"] = bool(valid) and sum(valid) / len(valid) >= 0.95
    levels = [float(w["level"]) for w in wins if "level" in w]
    if levels:
        r["measured"]["audio_level_log_energy"] = {"min": min(levels), "median": statistics.median(levels), "max": max(levels)}
    reads = g("READ")
    if reads:
        last = reads[-1]
        r["measured"]["last_read"] = last
        c["sensor_quality_ok"] = all(last.get(k) == "ok" for k in ("q", "ql", "qp", "qi"))
    h = g("HEALTH")
    if h:
        last = {k: int(v) for k, v in h[-1].items() if v.isdigit()}
        r["measured"]["health_last"] = last
        c["no_audio_overruns_after_first_report"] = len(h) > 1 and int(h[-1]["audio_overruns"]) == int(h[0]["audio_overruns"])
        c["heap_min_>_4KB"] = last.get("heap_min", 0) > 4096
    if tasks:
        r["measured"]["stack_hwm_words"] = {k: int(v.get("hwm", 0)) for k, v in tasks.items()}
        c["stack_hwm_>_48_words"] = all(int(v.get("hwm", 0)) > 48 for v in tasks.values())
    c["no_fatal"] = not fatal
    c["no_truncated_lines"] = truncated == 0
    c["led_test_3_phases_logged"] = len(g("LEDTEST")) >= 3
    r["measured"]["truncated_lines"] = truncated
    r["events"] = [e for e in g("EVT")][-30:]
    r["pass"] = all(v is True for v in c.values())
    for k, v in c.items():
        print(f"{k}: {'PASS' if v is True else 'FAIL'}")
    print(json.dumps(r["measured"], indent=1))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(r, f, indent=2)
    return 0 if r["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
