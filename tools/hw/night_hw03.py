"""HW-03 part 1 — SILENT unattended overnight runner (docs/hardware/hw03_night_batch.md).

Runs only with --approved HW-03-NIGHT (the user's approval text names it). Never reads stdin.
No speaker playback, no microphone/acoustic test, no Wi-Fi/router action, no firewall change.

Sequence (any stop condition -> SAFE END):
  P  pre-checks: one ST-LINK, laptop IP, firewall rule present, ELF == pinned hash
  1  preflight probe_readonly.py --expect main-hw02 (read-only)
  2  start ONE serial capture (stop file) + backend (HTTPS 8443)
  3  ONE upload of the pinned image (prepared_HW-03.json: env + hash) (upload_guard G1-G3; 2 inherent resets)
  4  identity: #ID fw=bm-main, frozen model + threshold, dump per env, net=1, buz=muted; #BUZ muted=1
  5  network: #NET link=up, #TEL ok=1, readings in the backend DB; app requests from the phone (if any)
  6  backend outage (laptop server stopped 120 s, Wi-Fi untouched) -> buffered records delivered after restart
  7  soak (default 60 min): #HEALTH, no #FATAL, no unexpected #BOOT
  8  final log checks
SAFE END: stop backend -> PARK (OpenOCD 'reset halt', 1 reset) -> verify console silence -> stop capture.
Throughout: any '#BUZ ... muted=0' or '#BUZMUTE,muted=0' line -> immediate SAFE END.

Usage (project root): .venv\\Scripts\\python tools\\hw\\night_hw03.py --approved HW-03-NIGHT --session <id> [--soak-min 60]
"""
from __future__ import annotations

import argparse
import ctypes
import datetime as dt
import hashlib
import json
import os
import pathlib
import re
import socket
import sqlite3
import subprocess
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from common import OPENOCD, OPENOCD_SCRIPTS, list_stlink_ports  # noqa: E402
from session_common import ROOT, LogTail, require_identity  # noqa: E402

APPROVAL = "HW-03-NIGHT"
LAPTOP_IP = "192.168.0.104"
PY = sys.executable
PIO = str(pathlib.Path.home() / ".platformio" / "penv" / "Scripts" / "pio.exe")
DB = ROOT / "backend" / "data" / "monitor.sqlite3"
PIN_FILE = ROOT / "evidence" / "hardware" / "prepared_HW-03.json"


def expected_identity() -> dict:
    """The pinned image's identity: model/threshold from the freeze record, dump flag from the env."""
    frozen = json.loads((ROOT / "ml" / "models" / "frozen.json").read_text(encoding="utf-8"))
    env = json.loads(PIN_FILE.read_text(encoding="utf-8"))["env"]
    return {"fw": "bm-main", "model": frozen["model_id"], "thr": round(frozen["threshold"], 2), "feat": "BMFEAT1",
            "dump": 1 if env == "netfeat" else 0, "net": 1, "buz": "muted"}
PARK_CMDS = ["reset halt"]


class Stop(Exception):
    pass


# ---------- pure helpers (unit-tested) ----------
def mute_violation(lines: list[str]) -> str | None:
    for l in lines:
        if ("#BUZ," in l or "#BUZMUTE," in l) and re.search(r"muted=0\b", l):
            return l.strip()
    return None


def network_state(lines: list[str]) -> dict:
    return {"link_up": any("#NET,link=up" in l for l in lines),
            "tel_ok": any(l.find("#TEL,") >= 0 and re.search(r"\bok=1\b", l) for l in lines),
            "tel_fail": sum(1 for l in lines if "#TEL," in l and re.search(r"\bok=0\b", l))}


def phone_requests(access_log: str, laptop_ip: str = LAPTOP_IP) -> int:
    n = 0
    for l in access_log.splitlines():
        m = re.search(r"(\d+\.\d+\.\d+\.\d+):\d+ - \"GET /api/v1/(status|alerts|events|readings)", l)
        if m and m.group(1) not in ("127.0.0.1", laptop_ip):
            n += 1
    return n


def parked_ok(openocd_text: str, rc: int) -> bool:
    return rc == 0 and bool(re.search(r"halted due to (debug-request|breakpoint)|target halted", openocd_text))


# ---------- runner ----------
class Night:
    def __init__(self, session: str, soak_min: float):
        if not re.fullmatch(r"[A-Za-z0-9_-]{3,40}", session):
            raise SystemExit("session id: 3-40 chars [A-Za-z0-9_-]")
        self.dir = ROOT / "evidence" / "hardware" / f"night_{session}"
        if self.dir.exists():
            raise SystemExit(f"{self.dir} exists (evidence is never overwritten)")
        self.dir.mkdir(parents=True)
        self.soak_s = soak_min * 60
        self.serial_log = self.dir / "serial.log"
        self.stop_file = self.dir / "STOP_CAPTURE"
        self.cap = self.backend = None
        self.backend_logs: list[pathlib.Path] = []
        self.log: LogTail | None = None
        self.t_upload = None
        self.t_after_upload = None
        self.preflight_ran = False
        self.uploaded = False
        self.summary: dict = {"session": session, "approval": APPROVAL, "start_utc": self.now(), "steps": {},
                              "resets_used": 0, "uploads_used": 0, "speaker_playback": "none"}

    @staticmethod
    def now() -> str:
        return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")

    def step(self, name: str, ok: bool, **info):
        rec = {"utc": self.now(), "step": name, "ok": ok, **info}
        self.summary["steps"][name] = rec
        with open(self.dir / "steps.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")
        print(json.dumps(rec), flush=True)

    def wait(self, seconds: float, until=None):
        """Sleep while watching the mute and fatal conditions; returns early if until() is true."""
        end = time.time() + seconds
        while time.time() < end:
            self.watch()
            if until and until():
                return True
            time.sleep(2)
        return bool(until and until())

    def watch(self):
        if not self.log or self.t_upload is None:
            return
        v = mute_violation(self.log.since(self.t_upload, "#BUZ"))
        if v:
            raise Stop(f"buzzer mute violated: {v}")
        fat = self.log.since(self.t_upload, "#FATAL")
        if fat:
            raise Stop(f"#FATAL: {fat[-1][:200]}")
        if self.t_after_upload is None:
            return
        boots = self.log.since(self.t_after_upload + 15, "#BOOT,")   # the upload's own boot banner comes earlier
        if boots:
            raise Stop(f"unexpected reboot: {boots[-1][:200]}")

    # -- processes
    def start_backend(self, tag: str):
        p = self.dir / f"backend_{tag}.log"
        self.backend_logs.append(p)
        self.backend = subprocess.Popen([PY, str(ROOT / "backend" / "run_server.py"), "--config",
                                         str(ROOT / "backend" / "config.local.toml")], cwd=ROOT,
                                        stdout=open(p, "w", encoding="utf-8"), stderr=subprocess.STDOUT)
        if not self.wait(30, lambda: port_open(8443)):
            raise Stop("backend did not start listening on 8443")

    def stop_backend(self):
        if self.backend and self.backend.poll() is None:
            subprocess.run(["taskkill", "/PID", str(self.backend.pid), "/T", "/F"], capture_output=True)
            self.backend.wait(timeout=15)
        self.backend = None
        for _ in range(15):
            if not port_open(8443):
                return True
            time.sleep(1)
        return False

    # -- phases
    def prechecks(self):
        st = [p["device"] for p in list_stlink_ports() if p["is_stlink"]]
        ip = local_ip()
        fw = subprocess.run(["powershell", "-NoProfile", "-Command",
                             "(Get-NetFirewallRule -DisplayName 'BCA182*' | Where-Object Enabled -eq 'True' | Measure-Object).Count"],
                            capture_output=True, text=True).stdout.strip()
        pin = json.loads(PIN_FILE.read_text(encoding="utf-8"))
        self.env = pin["env"]
        elf = hashlib.sha256((ROOT / ".pio" / "build" / self.env / "firmware.elf").read_bytes()).hexdigest()
        ok = len(st) == 1 and ip == LAPTOP_IP and fw == "1" and elf == pin["elf_sha256"]
        self.step("P_prechecks", ok, stlink=st, laptop_ip=ip, firewall_rules=fw, elf_sha256=elf, pin=pin["elf_sha256"])
        if not ok:
            raise Stop("pre-checks failed")

    def preflight(self):
        self.preflight_ran = True
        r = subprocess.run([PY, str(ROOT / "tools" / "hw" / "probe_readonly.py"), "--expect", "main-hw02"],
                           cwd=ROOT, capture_output=True, text=True, timeout=300)
        (self.dir / "preflight.txt").write_text(r.stdout + r.stderr, encoding="utf-8")
        self.step("1_preflight", r.returncode == 0, rc=r.returncode)
        if r.returncode != 0:
            raise Stop("preflight failed")

    def start(self):
        self.cap = subprocess.Popen([PY, str(ROOT / "tools" / "hw" / "serial_capture.py"), "--auto", "--seconds", "28800",
                                     "--stop-file", str(self.stop_file), "--out", str(self.serial_log)], cwd=ROOT,
                                    stdout=subprocess.DEVNULL, stderr=open(self.dir / "capture_stderr.txt", "w"))
        time.sleep(3)
        if self.cap.poll() is not None:
            raise Stop("serial capture did not start")
        self.log = LogTail(self.serial_log)
        self.start_backend("a")
        self.step("2_capture_backend", True)

    def upload(self):
        env = {**os.environ, "BM_APPROVED_BATCH": "HW-03"}
        self.t_upload = time.time()
        self.summary["uploads_used"] = 1
        self.summary["resets_used"] += 2
        r = subprocess.run([PIO, "run", "-e", self.env, "-t", "upload"], cwd=ROOT, env=env,
                           capture_output=True, text=True, timeout=600)
        self.t_after_upload = time.time()
        out = r.stdout + r.stderr
        (self.dir / "upload.log").write_text(out, encoding="utf-8")
        ok = r.returncode == 0 and "Verified OK" in out and "UPLOAD REFUSED" not in out
        self.uploaded = ok or "Programming Started" in out
        self.step("3_upload", ok, rc=r.returncode, verified="Verified OK" in out, refused="UPLOAD REFUSED" in out)
        if not ok:
            raise Stop("upload failed or refused")

    def identity(self):
        try:
            got = require_identity(self.log, self.t_upload, expected_identity(), wait_s=60)
        except SystemExit as e:
            self.step("4_identity", False, reason=str(e))
            raise Stop(str(e))
        buz = self.log.since(self.t_upload, "#BUZ,")
        ok = any("muted=1" in l for l in buz)
        self.step("4_identity", ok, identity=got, buz_lines=buz[:3])
        if not ok:
            raise Stop("no '#BUZ ... muted=1' evidence after boot")

    def network(self) -> bool:
        t0 = self.t_upload
        self.wait(300, lambda: network_state(self.log.since(t0, "#"))["tel_ok"])
        ns = network_state(self.log.since(t0, "#"))
        rows = db_count("SELECT COUNT(*) FROM readings WHERE received_at_ms > ?", int(t0 * 1000))
        self.wait(120)                      # window for the phone app (opened by the user before sleeping)
        phone = phone_requests("".join(p.read_text(encoding="utf-8", errors="replace") for p in self.backend_logs))
        ok = ns["link_up"] and ns["tel_ok"] and rows > 0
        self.step("5_network", ok, **ns, db_readings_since_upload=rows, phone_app_requests=phone,
                  note="phone count is backend access-log requests from LAN clients other than the laptop")
        return ok

    def backend_outage(self):
        t0 = time.time()
        stopped = self.stop_backend()
        self.wait(120)
        t1 = time.time()
        self.start_backend("b")
        self.wait(180, lambda: any(re.search(r"\bok=1\b", l) for l in self.log.since(t1, "#TEL,")))
        fails = [l for l in self.log.since(t0, "#TEL,") if re.search(r"\bok=0\b", l)]
        recovered = any(re.search(r"\bok=1\b", l) for l in self.log.since(t1, "#TEL,"))
        self.wait(30)
        buffered = db_count("SELECT COUNT(*) FROM readings WHERE captured_at_ms BETWEEN ? AND ? AND received_at_ms > ?",
                            int(t0 * 1000), int(t1 * 1000), int(t1 * 1000))
        ok = stopped and recovered and buffered > 0
        self.step("6_backend_outage", ok, kind="backend outage (laptop server stopped); Wi-Fi untouched",
                  outage_s=round(t1 - t0), tel_failures_during=len(fails), recovered=recovered,
                  readings_captured_during_outage_delivered_after=buffered)

    def soak(self):
        t0 = time.time()
        self.wait(self.soak_s)
        h = self.log.since(t0, "#HEALTH")
        self.step("7_soak", True, minutes=round((time.time() - t0) / 60, 1), health_lines=len(h),
                  last_health=h[-1][:400] if h else None)

    def final_checks(self):
        r = subprocess.run([PY, str(ROOT / "tools" / "hw" / "check_main_log.py"), str(self.serial_log), "--json",
                            str(self.dir / "checks.json")], cwd=ROOT, capture_output=True, text=True, timeout=300)
        self.step("8_final_checks", r.returncode == 0, rc=r.returncode, tail=(r.stdout + r.stderr)[-1500:])

    def safe_end(self, reason: str):
        self.summary["end_reason"] = reason
        self.step("E1_backend_stopped", self.stop_backend())
        cmd = [str(OPENOCD), "-s", str(OPENOCD_SCRIPTS), "-f", "interface/stlink.cfg", "-c", "transport select swd",
               "-f", "target/stm32f4x.cfg", "-c", "reset_config none", "-c", "init"]
        for c in PARK_CMDS:
            cmd += ["-c", c]
        cmd += ["-c", "shutdown"]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
            text, rc = r.stdout + r.stderr, r.returncode
        except Exception as e:  # noqa: BLE001
            text, rc = f"openocd failed to run: {e}", -1
        (self.dir / "park_openocd.log").write_text(" ".join(cmd) + "\n\n" + text, encoding="utf-8")
        self.summary["resets_used"] += 1
        parked = parked_ok(text, rc)
        t_park = time.time()
        time.sleep(35)                                   # #HEALTH/#ID would appear every 10 s if the CPU ran
        after = self.log.since(t_park + 2, "#") if self.log else None
        silent = parked and after == []
        self.step("E2_park", parked, rc=rc, console_lines_after_park=None if after is None else len(after), console_silent_35s=silent)
        self.stop_file.write_text("stop\n")
        if self.cap:
            try:
                self.cap.wait(timeout=20)
            except subprocess.TimeoutExpired:
                self.cap.kill()
        self.step("E3_capture_stopped", self.cap is None or self.cap.poll() is not None)
        self.summary["end_state"] = {
            "stm32": "halted after reset (debug halt) - verified by OpenOCD output and console silence" if silent
                     else "NOT verified halted - see park_openocd.log",
            "rw007_radio": "not controlled: the separate RW007 module may still be powered (and possibly associated)",
            "buzzer_after_park": "STM32 pins in reset state; buzzer output not driven by firmware (not acoustically verified)",
            "board_power": "still ON (USB) - the user switches it OFF/ON in the morning",
            "backend": "stopped", "serial_capture": "stopped (stop file)", "laptop_speaker": "not used"}


def port_open(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            return True
    except OSError:
        return False


def local_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.168.0.1", 9))                   # no packet is sent for UDP connect
        return s.getsockname()[0]
    finally:
        s.close()


def db_count(sql: str, *args) -> int:
    if not DB.exists():
        return 0
    con = sqlite3.connect(f"file:{DB.as_posix()}?mode=ro", uri=True)
    try:
        return int(con.execute(sql, args).fetchone()[0])
    finally:
        con.close()


def keep_awake(on: bool):
    try:  # ES_CONTINUOUS | ES_SYSTEM_REQUIRED while running; cleared at the end (no setting changed)
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | (0x00000001 if on else 0))
    except Exception:  # noqa: BLE001
        pass


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--approved", required=True)
    ap.add_argument("--session", required=True)
    ap.add_argument("--soak-min", type=float, default=60)
    a = ap.parse_args()
    if a.approved != APPROVAL:
        raise SystemExit(f"refused: --approved must be {APPROVAL}")
    sys.stdin = open(os.devnull)                      # any accidental input() fails instead of waiting
    n = Night(a.session, a.soak_min)
    keep_awake(True)
    reason = "completed"
    try:
        n.prechecks()
        n.preflight()
        n.start()
        n.upload()
        n.identity()
        if n.network():
            n.backend_outage()
        else:
            n.step("6_backend_outage", False, skipped="network not up - outage test not meaningful")
        n.soak()
        n.final_checks()
    except Stop as e:
        reason = f"STOP: {e}"
        n.step("STOP", False, reason=str(e))
    except Exception as e:  # noqa: BLE001
        reason = f"ERROR: {type(e).__name__}: {e}"
        n.step("ERROR", False, reason=reason)
    finally:
        if n.uploaded or n.cap is not None or n.preflight_ran:
            n.safe_end(reason)
        else:
            n.summary["end_reason"] = reason
            n.summary["end_state"] = {"board": "untouched (stopped before capture/upload); still running HW-02 image"}
        keep_awake(False)
        n.summary["end_utc"] = n.now()
        (n.dir / "summary.json").write_text(json.dumps(n.summary, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(n.summary, indent=2))
    return 0 if reason == "completed" else 1


if __name__ == "__main__":
    sys.exit(main())
