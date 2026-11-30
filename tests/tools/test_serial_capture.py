"""serial_capture.py stop-file behaviour with a FAKE serial port (no hardware)."""
import pathlib
import sys
import threading
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "hw"))
import serial_capture as sc  # noqa: E402


class FakeSerial:
    def __init__(self, *a, **k):
        self.n = 0

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self, n):
        time.sleep(0.05)
        self.n += 1
        return f"[{self.n}] #WIN,t={self.n}\r\n".encode()


def run(tmp_path, monkeypatch, seconds, stop_after=None, stale=False):
    monkeypatch.setattr(sc.serial, "Serial", FakeSerial)
    out, stop = tmp_path / "serial.log", tmp_path / "STOP_CAPTURE"
    if stale:
        stop.write_text("old")
    if stop_after is not None:
        threading.Timer(stop_after, lambda: stop.write_text("stop")).start()
    monkeypatch.setattr(sys, "argv", ["x", "--port", "COMX", "--seconds", str(seconds), "--out", str(out),
                                      "--stop-file", str(stop)])
    t0 = time.time()
    rc = sc.main()
    return rc, time.time() - t0, out.read_text().splitlines()[-1]


def test_stop_file_ends_long_capture_early(tmp_path, monkeypatch):
    rc, dt, footer = run(tmp_path, monkeypatch, seconds=3600, stop_after=0.6)
    assert rc == 0 and dt < 5 and "reason=stop-file" in footer


def test_stale_stop_file_is_removed_and_duration_applies(tmp_path, monkeypatch):
    rc, dt, footer = run(tmp_path, monkeypatch, seconds=0.5, stale=True)
    assert rc == 0 and dt >= 0.5 and "reason=duration" in footer


def test_existing_log_is_appended_not_overwritten(tmp_path, monkeypatch):
    out = tmp_path / "serial.log"
    out.write_text("2026-11-19T10:57:15Z\t[9894604] #WIN,old evidence\n")
    monkeypatch.setattr(sc.serial, "Serial", FakeSerial)
    monkeypatch.setattr(sys, "argv", ["x", "--port", "COMX", "--seconds", "0.4", "--out", str(out)])
    assert sc.main() == 0
    text = out.read_text().splitlines()
    assert text[0].endswith("#WIN,old evidence")                 # earlier evidence kept, first
    assert text[1].startswith("# append: existing")
    assert any("#WIN,t=1" in l for l in text) and "reason=duration" in text[-1]


class DroppingSerial(FakeSerial):
    """First connection delivers 3 lines then fails like a vanished ST-LINK; later ones work."""
    opened = 0

    def __init__(self, *a, **k):
        super().__init__()
        DroppingSerial.opened += 1
        self.first = DroppingSerial.opened == 1

    def read(self, n):
        if self.first and self.n >= 3:
            raise sc.serial.SerialException("ClearCommError failed (PermissionError(13, ...))")
        return super().read(n)


def test_disconnect_is_recorded_and_capture_reconnects(tmp_path, monkeypatch):
    DroppingSerial.opened = 0
    monkeypatch.setattr(sc.serial, "Serial", DroppingSerial)
    seen = {"n": 0}

    def present(args, port):                 # port absent for two polls, then back
        seen["n"] += 1
        return port if seen["n"] > 2 else None

    monkeypatch.setattr(sc, "port_present", present)
    out = tmp_path / "serial.log"
    monkeypatch.setattr(sys, "argv", ["x", "--port", "COMX", "--seconds", "4", "--out", str(out)])
    assert sc.main() == 0
    text = out.read_text().splitlines()
    i_disc = next(i for i, l in enumerate(text) if l.startswith("# disconnected port=COMX"))
    i_rec = next(i for i, l in enumerate(text) if l.startswith("# reconnected port=COMX"))
    assert i_disc < i_rec
    assert sum("#WIN" in l for l in text[:i_disc]) == 3              # lines before the drop kept
    assert any("#WIN" in l for l in text[i_rec:])                     # capture resumed after the drop
    assert "disconnects=1" in text[-1] and "reason=duration" in text[-1]


def test_port_still_absent_at_end_is_reported(tmp_path, monkeypatch):
    DroppingSerial.opened = 0
    monkeypatch.setattr(sc.serial, "Serial", DroppingSerial)
    monkeypatch.setattr(sc, "port_present", lambda args, port: None)
    out = tmp_path / "serial.log"
    monkeypatch.setattr(sys, "argv", ["x", "--port", "COMX", "--seconds", "1.5", "--out", str(out)])
    assert sc.main() == 0
    assert "reason=port-absent-at-end" in out.read_text().splitlines()[-1]
