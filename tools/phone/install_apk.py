"""Install/update ONLY this project's APK on the one connected test phone, launch it, and record evidence.

Scope (user authorisation 2026-11-18): install or update edu.bca182.babymonitor; nothing else.
Reads from the phone only: the device list, model / Android version properties (to confirm the
target), this package's install record, and log lines of THIS app's own process. It does not list
other apps, read files, take screenshots, or read other apps' logs.

"Launched" here means the activity started and the process stayed alive. It does NOT show backend
communication: that needs the backend running and the firewall decision (HW-03 package).

Usage (project root):  .venv\\Scripts\\python tools\\phone\\install_apk.py [--expect-sha256 <hex>]
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import pathlib
import re
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
ADB = ROOT / ".tools" / "sdk" / "platform-tools" / "adb.exe"
APK = ROOT / "android" / "app" / "build" / "outputs" / "apk" / "debug" / "app-debug.apk"
PKG = "edu.bca182.babymonitor"
ACTIVITY = f"{PKG}/.MainActivity"


def parse_devices(text: str) -> list[tuple[str, str]]:
    """`adb devices` output -> [(serial, state)]."""
    out = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("List of devices") or line.startswith("*"):
            continue
        parts = line.split()
        if len(parts) >= 2:
            out.append((parts[0], parts[1]))
    return out


def parse_am_start(text: str) -> dict:
    status = re.search(r"^Status:\s*(\S+)", text, re.M)
    total = re.search(r"^TotalTime:\s*(\d+)", text, re.M)
    return {"status": status.group(1) if status else None, "total_ms": int(total.group(1)) if total else None,
            "error": bool(re.search(r"^Error", text, re.M))}


def adb(*args: str, serial: str | None = None, timeout: int = 120) -> str:
    cmd = [str(ADB)] + (["-s", serial] if serial else []) + list(args)
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    return (p.stdout or "") + (p.stderr or "")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--expect-sha256", help="refuse unless the APK has this SHA-256")
    a = ap.parse_args()
    rec: dict = {"utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "package": PKG}
    apk_sha = hashlib.sha256(APK.read_bytes()).hexdigest()
    rec["apk_sha256"] = apk_sha
    if a.expect_sha256 and a.expect_sha256.lower() != apk_sha:
        sys.exit(f"STOP: APK SHA-256 {apk_sha} differs from the expected one")

    devs = parse_devices(adb("devices"))
    ready = [d for d in devs if d[1] == "device"]
    if any(d[1] == "unauthorized" for d in devs):
        sys.exit("STOP: phone is 'unauthorized' - unlock it and tap Allow on the 'Allow USB debugging?' prompt")
    if len(ready) != 1:
        sys.exit(f"STOP: expected exactly one authorised phone, found {devs}")
    serial = ready[0][0]
    rec["device"] = {k: adb("shell", "getprop", p, serial=serial).strip() for k, p in
                     (("model", "ro.product.model"), ("android", "ro.build.version.release"),
                      ("sdk", "ro.build.version.sdk"))}
    print("phone:", rec["device"])

    out = adb("install", "-r", str(APK), serial=serial, timeout=300)
    rec["install_output"] = out.strip().splitlines()[-1:] if out.strip() else []
    rec["installed"] = "Success" in out
    if not rec["installed"]:
        _save(rec)
        sys.exit(f"STOP: install failed: {out.strip()}")
    info = adb("shell", "dumpsys", "package", PKG, serial=serial)
    rec["version"] = (re.search(r"versionName=(\S+)", info) or [None, None])[1]
    rec["last_update"] = (re.search(r"lastUpdateTime=([^\r\n]+)", info) or [None, None])[1]

    # No `logcat -c` (would clear other apps' logs): the fresh PID below already isolates this launch.
    rec["launch"] = parse_am_start(adb("shell", "am", "start", "-W", "-n", ACTIVITY, serial=serial))
    time.sleep(5)
    pid = adb("shell", "pidof", PKG, serial=serial).strip()
    rec["process_alive_after_5s"] = bool(pid)
    if pid:
        errs = adb("logcat", "-d", f"--pid={pid}", "-v", "time", "*:E", serial=serial).strip().splitlines()
        rec["app_error_lines"] = errs[-20:]
    rec["launched"] = rec["launch"]["status"] == "ok" and rec["process_alive_after_5s"]
    rec["backend_communication"] = "NOT TESTED here - needs backend + firewall decision (HW-03 package)"
    _save(rec)
    print(json.dumps(rec, indent=2))
    print("\nLAUNCH " + ("OK" if rec["launched"] else "NOT CONFIRMED") +
          ". Please tell Claude what the app's first screen shows (no screenshot is taken).")
    return 0 if rec["launched"] else 4


def _save(rec: dict) -> None:
    d = ROOT / "evidence" / "phone"
    d.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    (d / f"install_{stamp}.json").write_text(json.dumps(rec, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
