"""Shared pieces for approved hardware-session runners (capture, evaluation, notification trials).

Every runner:
  - requires an explicit session id and writes evidence/hardware/<session>/ (refuses to overwrite);
  - verifies its input manifest (file exists, SHA-256 matches, licence present, split allowed);
  - logs every operator cue and answer with UTC time to cues.jsonl;
  - records accepted/rejected items with reasons, checks every saved file after writing, and
  - writes COMPLETE.json only when all required items were accepted (otherwise INCOMPLETE.json).
Runners never upload, reset or erase: the board must already run the approved image.
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
import pathlib
import re
import threading
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
HW = ROOT / "evidence" / "hardware"


def utc() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds")


def sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


class Session:
    def __init__(self, session_id: str, kind: str):
        if not re.fullmatch(r"[A-Za-z0-9_-]{3,40}", session_id):
            raise SystemExit("session id: 3-40 chars [A-Za-z0-9_-]")
        self.dir = HW / f"{kind}_{session_id}"
        if self.dir.exists():
            raise SystemExit(f"{self.dir} exists: choose a new session id (evidence is never overwritten)")
        self.dir.mkdir(parents=True)
        self.cues = open(self.dir / "cues.jsonl", "a", encoding="utf-8")
        self.accepted, self.rejected = [], []

    def cue(self, text: str, ask: bool = False, choices: tuple[str, ...] = ()) -> str:
        print(f"\n>>> {text}")
        ans = ""
        if ask:
            while True:
                ans = input("    answer" + (f" {list(choices)}" if choices else "") + ": ").strip()
                if not choices or ans in choices:
                    break
        self.cues.write(json.dumps({"utc": utc(), "cue": text, "answer": ans}) + "\n")
        self.cues.flush()
        return ans

    def accept(self, item: dict):
        self.accepted.append(item)

    def reject(self, item: dict, reason: str):
        self.rejected.append({**item, "reason": reason})

    def finish(self, required: int, extra: dict | None = None, ok: bool | None = None) -> bool:
        """COMPLETE.json only if the accepted count reaches `required` AND the caller's explicit
        minimums condition `ok` (when given) holds; otherwise INCOMPLETE.json. Rejections are kept."""
        ok = len(self.accepted) >= required and (ok is None or ok)
        rec = {"utc": utc(), "accepted": len(self.accepted), "rejected": len(self.rejected), "required": required,
               "rejections": self.rejected, **(extra or {})}
        name = "COMPLETE.json" if ok else "INCOMPLETE.json"
        (self.dir / name).write_text(json.dumps(rec, indent=2) + "\n", encoding="utf-8")
        print(f"\n{name}: accepted {len(self.accepted)}/{required}, rejected {len(self.rejected)} -> {self.dir}")
        return ok


class SerialLog:
    """Background reader: every line timestamped (host UTC + monotonic) to serial.log; tagged lines
    are also kept in memory for the runner to wait on (e.g. '#FEAT', '#WIN', '#EVT')."""

    def __init__(self, port: str, path: pathlib.Path):
        import serial  # pyserial (PlatformIO Python); imported lazily so host tests need no port library
        self.s = serial.Serial(port, 115200, timeout=0.1)
        self.f = open(path, "w", encoding="utf-8", newline="\n")
        self.lines: list[tuple[float, str]] = []
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.th = threading.Thread(target=self._run, daemon=True)
        self.th.start()

    def _run(self):
        buf = b""
        while not self.stop.is_set():
            buf += self.s.read(1024)
            while b"\n" in buf:
                raw, buf = buf.split(b"\n", 1)
                line = raw.decode("utf-8", "replace").rstrip("\r")
                t = time.monotonic()
                self.f.write(f"{utc()}\t{line}\n")
                self.f.flush()
                with self.lock:
                    self.lines.append((t, line))

    def since(self, t0: float, tag: str) -> list[str]:
        with self.lock:
            return [l for t, l in self.lines if t >= t0 and tag in l]

    def close(self):
        self.stop.set()
        self.th.join(timeout=2)
        self.s.close()
        self.f.close()


def read_manifest(path: pathlib.Path, allowed_splits: set[str]) -> list[dict]:
    """Playback manifest: clip_id, path (relative to ml/data/raw), sha256, label, split, licence, group."""
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    bad = []
    for r in rows:
        p = ROOT / "ml" / "data" / "raw" / r["path"]
        if not p.exists():
            bad.append((r["clip_id"], "missing file"))
        elif sha256(p) != r["sha256"]:
            bad.append((r["clip_id"], "sha256 mismatch"))
        elif not r.get("licence"):
            bad.append((r["clip_id"], "no licence"))
        elif r["split"] not in allowed_splits:
            bad.append((r["clip_id"], f"split '{r['split']}' not allowed here"))
    if bad:
        raise SystemExit(f"manifest {path.name} rejected: {bad[:5]} (+{max(0, len(bad) - 5)} more)")
    return rows


# ---------------------------------------------------------------------------------------------
# Log source that tails the ONE continuous session capture (tools/hw/serial_capture.py writes
# "<host UTC ISO>\t<line>"), so several runners can share the board console without opening
# the serial port twice. Times are host epoch seconds (same clock as the backend).
class LogTail:
    def __init__(self, path: pathlib.Path):
        self.path = pathlib.Path(path)
        self.pos = 0
        self.buf = ""
        self.lines: list[tuple[float, str]] = []

    def poll(self) -> None:
        if not self.path.exists():
            return
        with open(self.path, encoding="utf-8", errors="replace") as f:
            f.seek(self.pos)
            chunk = f.read()
            self.pos = f.tell()
        parts = (self.buf + chunk).split(chr(10))
        self.buf = parts.pop()                     # incomplete last line: wait for the rest
        for raw in parts:
            raw = raw.rstrip(chr(13))
            if raw.startswith("#") or "\t" not in raw:
                continue
            ts, line = raw.split("\t", 1)
            try:
                t = dt.datetime.fromisoformat(ts).timestamp()
            except ValueError:
                continue
            self.lines.append((t, line))

    def since(self, t0: float, tag: str) -> list[str]:
        self.poll()
        return [l for t, l in self.lines if t >= t0 and tag in l]

    def since_t(self, t0: float, tag: str) -> list[tuple[float, str]]:
        self.poll()
        return [(t, l) for t, l in self.lines if t >= t0 and tag in l]


ID_RE = re.compile(r"#ID,fw=([^,]+),ver=([^,]+),build=([^,]+),boot_id=(\d+),model=([^,]+),thr=([\d.]+),feat=([^,]+),"
                   r"dump=(\d),net=(\d)(?:,buz=(\w+))?")


def require_identity(log, since: float, expect: dict, wait_s: float = 25.0, now=time.time, sleep=time.sleep) -> dict:
    """Positive identification from the periodic #ID line (every 10 s). Absence of an #ID line
    (or any mismatch) is a STOP - a missing boot banner can never let unknown firmware pass."""
    deadline = now() + wait_s
    while True:
        ids = [ID_RE.search(l) for l in log.since(since, "#ID,")]
        ids = [m for m in ids if m]
        if ids:
            m = ids[-1]
            got = {"fw": m.group(1), "ver": m.group(2), "build": m.group(3), "boot_id": m.group(4),
                   "model": m.group(5), "thr": float(m.group(6)), "feat": m.group(7),
                   "dump": int(m.group(8)), "net": int(m.group(9)), "buz": m.group(10)}
            bad = {k: (v, got.get(k)) for k, v in expect.items() if got.get(k) != v}
            if bad:
                raise SystemExit(f"STOP: running firmware does not match: {bad}")
            return got
        if now() >= deadline:
            raise SystemExit("STOP: no #ID line from the board - firmware not positively identified")
        sleep(1.0)
