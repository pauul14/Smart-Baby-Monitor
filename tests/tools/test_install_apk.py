"""install_apk.py output parsing (synthetic adb text; no phone)."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tools" / "phone"))
import install_apk as ia  # noqa: E402


def test_parse_devices_states():
    txt = "* daemon started successfully\nList of devices attached\nABC123\tdevice\nXYZ\tunauthorized\n\n"
    assert ia.parse_devices(txt) == [("ABC123", "device"), ("XYZ", "unauthorized")]
    assert ia.parse_devices("List of devices attached\n\n") == []


def test_parse_am_start():
    ok = "Starting: Intent { cmp=edu.bca182.babymonitor/.MainActivity }\nStatus: ok\nActivity: x\nTotalTime: 812\nComplete\n"
    assert ia.parse_am_start(ok) == {"status": "ok", "total_ms": 812, "error": False}
    bad = "Starting: Intent {}\nError type 3\nError: Activity class does not exist.\n"
    r = ia.parse_am_start(bad)
    assert r["status"] is None and r["error"]
