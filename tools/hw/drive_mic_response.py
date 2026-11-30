"""Drive `mic_response.py` for an attended session: answers the volume/distance cue with the APPROVED values,
starts the quiet phase, and waits for the operator before the clap window (file <session dir>/CLAP_GO,
created when the operator says "go").

Usage: python tools/hw/drive_mic_response.py <session dir> <serial.log> "<volume/distance text>"
"""
from __future__ import annotations

import pathlib
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
PY = str(ROOT / ".venv" / "Scripts" / "python.exe")


def main() -> int:
    d, log, voldist = pathlib.Path(sys.argv[1]), sys.argv[2], sys.argv[3]
    sess = d.name.replace("hw03_", "") + "m"
    p = subprocess.Popen([PY, "-u", str(ROOT / "tools" / "hw" / "mic_response.py"), "--session", sess, "--log", log],
                         cwd=str(ROOT), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, bufsize=1)
    for line in p.stdout:
        print(line, end="", flush=True)
        if "Laptop output volume" in line:
            p.stdin.write(voldist + "\n"); p.stdin.flush()
        elif "QUIET for 20 s" in line:
            p.stdin.write("\n"); p.stdin.flush()
        elif "CLAP 3-5 times" in line:
            print("[driver] WAITING for the operator's 'go' before the clap window ...", flush=True)
            while not (d / "CLAP_GO").exists():
                time.sleep(0.2)
            p.stdin.write("\n"); p.stdin.flush()
            print("[driver] clap window started", flush=True)
    return p.wait()


if __name__ == "__main__":
    sys.exit(main())
