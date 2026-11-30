"""Capture the RT-Spark console (ST-LINK VCP, 115200 8N1) to a timestamped log.

Every received line is written as "<host UTC ISO time>\t<line>" so device
ticks can be related to host time. Read-only: sends nothing to the board.

Long sessions: pass a generous --seconds (safety ceiling) together with --stop-file; the capture
ends as soon as that file exists (created by the operator/agent at the end of the session), so a
75-95 min session is never cut off by a fixed duration.

Evidence safety (after HW-03): the log is opened in APPEND mode (an existing file is never truncated), and a
port that disappears (board switched off, USB re-enumerated) is recorded as "# disconnected" and reopened when
it returns ("# reconnected"), within the same --seconds / --stop-file limits. Lines printed while the port is
absent cannot be captured; the markers make that gap visible.

Usage:
  python tools/hw/serial_capture.py --port COMx --seconds 70 --out evidence/hardware/<dir>/serial.log
  python tools/hw/serial_capture.py --auto --seconds 14400 --stop-file evidence/hardware/<dir>/STOP_CAPTURE --out evidence/hardware/<dir>/serial.log
  python tools/hw/serial_capture.py --auto --seconds 70 --out ...   (picks the single ST-LINK VCP)
"""
from __future__ import annotations

import argparse
import datetime as dt
import pathlib
import sys
import time

import serial

from common import list_stlink_ports


def pick_port(args) -> str:
    if args.port:
        return args.port
    st = [p["device"] for p in list_stlink_ports() if p["is_stlink"]]
    if len(st) != 1:
        sys.exit(f"STOP: expected exactly one ST-LINK VCP, found {st}")
    return st[0]


def port_present(args, port: str) -> str | None:
    """The port to reopen after a disconnect, or None while it is absent. --auto: the single ST-LINK VCP
    (Windows may give it the same COM name again; anything else is ambiguous and is NOT opened)."""
    from serial.tools import list_ports  # pyserial
    if args.auto and not args.port:
        st = [p["device"] for p in list_stlink_ports() if p["is_stlink"]]
        return st[0] if len(st) == 1 else None
    return port if any(p.device == port for p in list_ports.comports()) else None


def utc() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port")
    ap.add_argument("--auto", action="store_true")
    ap.add_argument("--seconds", type=float, default=70.0)
    ap.add_argument("--out", required=True)
    ap.add_argument("--stop-file", help="end the capture as soon as this file exists")
    args = ap.parse_args()
    port = pick_port(args)
    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    end = time.monotonic() + args.seconds
    stop = pathlib.Path(args.stop_file) if args.stop_file else None
    if stop is not None and stop.exists():
        stop.unlink()                          # a stale stop file from an earlier session must not end this one

    def stopped() -> bool:
        return stop is not None and stop.exists()

    def running() -> bool:
        return time.monotonic() < end and not stopped()

    lines = disconnects = 0
    reason = None
    # APPEND, never truncate: an existing log is evidence (HW-03: a restart on the same path would have erased it).
    existing = out.stat().st_size if out.exists() else 0
    with open(out, "a", encoding="utf-8", newline="\n") as f:
        if existing:
            f.write(f"# append: existing {existing} bytes above were kept; new capture follows\n")
        f.write(f"# capture port={port} start={dt.datetime.now(dt.timezone.utc).isoformat()} seconds={args.seconds}\n")
        f.flush()
        while running():
            try:
                with serial.Serial(port, 115200, timeout=0.2) as s:
                    if disconnects:
                        f.write(f"# reconnected port={port} utc={utc()} (lines while disconnected were not captured)\n")
                        f.flush()
                    buf = b""
                    while running():
                        buf += s.read(512)
                        while b"\n" in buf:
                            raw, buf = buf.split(b"\n", 1)
                            line = raw.decode("utf-8", "replace").rstrip("\r")
                            f.write(f"{utc()}\t{line}\n")
                            f.flush()
                            print(line)
                            lines += 1
            except (serial.SerialException, OSError) as e:
                # board switched off / USB re-enumerated: record it, keep the file, wait for the port to return
                disconnects += 1
                f.write(f"# disconnected port={port} utc={utc()} error={type(e).__name__}\n")
                f.flush()
                print(f"[capture] disconnected ({type(e).__name__}); waiting for the port to return", flush=True)
                again = None
                while running() and again is None:
                    time.sleep(0.5)
                    again = port_present(args, port)
                if again is None:
                    reason = "port-absent-at-end"
                    break
                port = again
                time.sleep(0.5)                # let the driver settle; a failed open is just another disconnect
        if reason is None:
            reason = "stop-file" if stopped() else "duration"
        f.write(f"# end={dt.datetime.now(dt.timezone.utc).isoformat()} lines={lines} disconnects={disconnects} "
                f"reason={reason}\n")
    print(f"captured {lines} lines -> {out}")
    return 0 if lines else 3


if __name__ == "__main__":
    sys.exit(main())
