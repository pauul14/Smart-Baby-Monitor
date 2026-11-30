"""Drive `resilience_runner.py --scenario backend` for an attended session: this wrapper performs the two
laptop-side actions itself (stop / restart the backend) and waits for the OPERATOR's physical action (press UP,
then DOWN, on the board) until the file <session dir>/UP_DONE exists (created when the operator confirms).

Usage: python tools/hw/drive_backend_outage.py <session dir> <serial.log> [outage seconds]
"""
from __future__ import annotations

import os
import pathlib
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
PY = str(ROOT / ".venv" / "Scripts" / "python.exe")


def listeners() -> list[int]:
    out = subprocess.run(["powershell", "-NoProfile", "-Command",
                          "Get-NetTCPConnection -LocalPort 8443 -State Listen -ErrorAction SilentlyContinue | "
                          "ForEach-Object { $_.OwningProcess }"], capture_output=True, text=True).stdout
    return [int(x) for x in out.split() if x.strip().isdigit()]


def stop_backend() -> None:
    for pid in listeners():
        subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True)
    for _ in range(20):
        if not listeners():
            return
        time.sleep(0.5)


def start_backend(d: pathlib.Path) -> None:
    env = dict(os.environ, PYTHONUNBUFFERED="1")
    out = open(d / "backend_stdout_after_outage.log", "ab")
    err = open(d / "backend_stderr_after_outage.log", "ab")
    subprocess.Popen([PY, "-u", str(ROOT / "backend" / "run_server.py"), "--config", str(ROOT / "backend" / "config.local.toml")],
                     cwd=str(ROOT), stdout=out, stderr=err, creationflags=0x08000000)  # CREATE_NO_WINDOW
    for _ in range(40):
        if listeners():
            return
        time.sleep(0.5)


def main() -> int:
    d, log = pathlib.Path(sys.argv[1]), sys.argv[2]
    outage = sys.argv[3] if len(sys.argv) > 3 else "120"
    sess = d.name.replace("hw03_", "") + "b"
    p = subprocess.Popen([PY, "-u", str(ROOT / "tools" / "hw" / "resilience_runner.py"), "--scenario", "backend",
                          "--session", sess, "--log", log, "--server-ip", "192.168.0.104", "--outage-s", outage],
                         cwd=str(ROOT), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
    for line in p.stdout:
        print(line, end="", flush=True)
        if "Stop the BACKEND now" in line:
            stop_backend(); print(f"[driver] backend stopped (listeners now: {listeners()})", flush=True)
            p.stdin.write("\n"); p.stdin.flush()
        elif "Press UP once on the board now" in line:
            print("[driver] WAITING for the operator (UP, then DOWN) ...", flush=True)
            while not (d / "UP_DONE").exists():
                time.sleep(0.5)
            p.stdin.write("\n"); p.stdin.flush()
        elif "Restart the BACKEND now" in line:
            start_backend(d); print(f"[driver] backend restarted (listeners: {listeners()})", flush=True)
            p.stdin.write("\n"); p.stdin.flush()
    return p.wait()


if __name__ == "__main__":
    sys.exit(main())
