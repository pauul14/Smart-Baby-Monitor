"""Shared helpers for hardware-session tools (stdlib + pyserial from PlatformIO's Python)."""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import pathlib
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[2]
PIO_HOME = pathlib.Path(os.environ.get("PLATFORMIO_CORE_DIR", pathlib.Path.home() / ".platformio"))
OPENOCD = PIO_HOME / "packages" / "tool-openocd" / "bin" / "openocd.exe"
OPENOCD_SCRIPTS = PIO_HOME / "packages" / "tool-openocd" / "openocd" / "scripts"
ST_VID_PID = ("0483", "374B")  # ST-LINK/V2-1 (onboard, schematic sheet 12)


def utc_stamp() -> str:
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def evidence_dir(kind: str) -> pathlib.Path:
    d = ROOT / "evidence" / "hardware" / f"{kind}_{utc_stamp()}"
    d.mkdir(parents=True, exist_ok=False)
    return d


def write_json(path: pathlib.Path, obj) -> None:
    path.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def list_stlink_ports() -> list[dict]:
    """Return serial ports whose USB VID:PID is the onboard ST-LINK VCP."""
    from serial.tools import list_ports  # pyserial

    out = []
    for p in list_ports.comports():
        vid = f"{p.vid:04X}" if p.vid is not None else ""
        pid = f"{p.pid:04X}" if p.pid is not None else ""
        out.append({"device": p.device, "description": p.description, "vid": vid, "pid": pid,
                    "is_stlink": (vid, pid) == ST_VID_PID})
    return out


def run(cmd: list[str], timeout: float) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def redact(text: str) -> str:
    """Published evidence must not contain the Windows profile path (it holds a personal name)."""
    for h in sorted({str(pathlib.Path.home()), str(pathlib.Path.home()).replace("\\", "/")}, key=len, reverse=True):
        text = text.replace(h, "%USERPROFILE%")
    return text
