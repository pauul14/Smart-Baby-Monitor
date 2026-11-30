"""Drive `button_notification_smoke.py --trials 1` for an attended session: waits for the operator at each cue
(files <session dir>/SMOKE_UP_DONE and <session dir>/SMOKE_ACK_DONE, created when the operator confirms).

Usage: python tools/hw/drive_smoke.py <session dir> <serial.log>
"""
from __future__ import annotations

import pathlib
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
PY = str(ROOT / ".venv" / "Scripts" / "python.exe")


def wait_file(f: pathlib.Path) -> None:
    while not f.exists():
        time.sleep(0.2)


def main() -> int:
    d, log = pathlib.Path(sys.argv[1]), sys.argv[2]
    sess = d.name.replace("hw03_", "") + "g"
    p = subprocess.Popen([PY, "-u", str(ROOT / "tools" / "hw" / "button_notification_smoke.py"), "--session", sess,
                          "--log", log, "--trials", "1"], cwd=str(ROOT), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, text=True, bufsize=1)
    for line in p.stdout:
        print(line, end="", flush=True)
        if "press UP once on the board" in line:
            print("[driver] WAITING: operator presses UP", flush=True)
            wait_file(d / "SMOKE_UP_DONE"); p.stdin.write("\n"); p.stdin.flush()
        elif "Tap 'Acknowledge' on the phone" in line:
            print("[driver] WAITING: operator taps Acknowledge", flush=True)
            wait_file(d / "SMOKE_ACK_DONE"); p.stdin.write("\n"); p.stdin.flush()
    return p.wait()


if __name__ == "__main__":
    sys.exit(main())
