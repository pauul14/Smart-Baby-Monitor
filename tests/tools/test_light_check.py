"""light_check.analyse on SYNTHETIC #READ / #EVT lines (no hardware)."""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "hw"))
import light_check as lc  # noqa: E402

PH = {"base": {"t0": 0.0, "t1": 20.0}, "bright": {"t0": 21.0, "t1": 46.0}, "dark": {"t0": 47.0, "t1": 72.0}}


def read(t, lux, prox=3, q="ok"):
    return (t, f"[ {int(t * 1000)}] #READ,t={int(t * 1000)},temp=29.30,q=ok,rh=70.0,lux={lux},ql={q},prox={prox},qp=ok,tilt=0.2,qi=ok")


def evt(t, value, typ="light_change", state="point"):
    return (t, f"[ {int(t * 1000)}] #EVT,seq=9,t={int(t * 1000)},type={typ},state={state},value={value:.2f},conf=0.000,ref=0")


def good():
    return ([read(t, 5.6) for t in (2, 7, 12, 17)] + [read(t, 180.0) for t in (23, 28, 33, 38, 43)] +
            [evt(34.0, 180.0)] + [read(t, 0.0) for t in (49, 54, 59, 64, 69)] + [evt(60.0, 0.0)])


def test_good_run_passes():
    r = lc.analyse(PH, good())
    assert r["pass"], r
    assert r["phases"]["bright"]["lux_max"] == 180.0 and r["phases"]["dark"]["light_events"] == [0.0]


def test_too_weak_flashlight_fails_l2_l3():
    lines = [l for l in good() if "180" not in l[1]] + [read(t, 40.0) for t in (23, 28, 33)]
    r = lc.analyse(PH, lines)
    assert not r["checks"]["L2_bright_lux_ge_50"] and not r["checks"]["L3_bright_event"]


def test_room_not_dark_fails_l4_l5():
    lines = [l for l in good() if not (l[0] >= 47)] + [read(t, 14.0) for t in (49, 54, 59, 64, 69)]
    r = lc.analyse(PH, lines)
    assert not r["checks"]["L4_dark_lux_le_10"] and not r["checks"]["L5_dark_event"]


def test_event_value_decides_direction_and_grace_window():
    lines = [l for l in good() if "type=light_change" not in l[1]] + [evt(77.0, 0.0), evt(30.0, 180.0)]
    r = lc.analyse(PH, lines)                           # dark event 5 s after the phase: inside the 6 s grace
    assert r["checks"]["L5_dark_event"] and r["checks"]["L3_bright_event"]
    lines = [l for l in good() if "type=light_change" not in l[1]] + [evt(79.5, 0.0)]
    assert not lc.analyse(PH, lines)["checks"]["L5_dark_event"]


def test_obstruction_and_bad_quality_are_reported():
    lines = good() + [evt(30.0, 900.0, "obstruction", "start"), read(44, 999.0, q="fault")]
    r = lc.analyse(PH, lines)
    assert r["phases"]["bright"]["obstruction_starts"] == 1
    assert r["phases"]["bright"]["lux_max"] == 180.0                 # fault-quality reading excluded
