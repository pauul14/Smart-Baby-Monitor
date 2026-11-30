"""night_hw03.py decision helpers + LogTail partial-line handling (synthetic text; no hardware)."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tools" / "hw"))
import night_hw03 as nh  # noqa: E402
import session_common as sc  # noqa: E402


def test_mute_violation_detects_unmute_only():
    ok = ["[1] #BUZ,pattern=off,muted=1,t=1", "[2] #BUZ,pattern=env,muted=1,t=2"]
    assert nh.mute_violation(ok) is None
    assert nh.mute_violation(ok + ["[3] #BUZMUTE,muted=0,by=keys,t=3"])
    assert nh.mute_violation(["[4] #BUZ,pattern=cry,muted=0,t=4"])
    assert nh.mute_violation(["[5] #BUZ,pattern=cry,muted=10,t=5"]) is None   # no partial-number match


def test_network_state():
    lines = ["#NET,link=up,t=5,rc=0", "#TEL,post=1,len=9,records=1,seq=1..1,ok=0", "#TEL,post=2,len=9,records=1,seq=1..2,ok=1"]
    assert nh.network_state(lines) == {"link_up": True, "tel_ok": True, "tel_fail": 1}
    off = ["#TEL,post=1,len=9,records=1,seq=1..1,ok=0,transport=none(offline build)"]
    assert nh.network_state(off) == {"link_up": False, "tel_ok": False, "tel_fail": 1}


def test_phone_requests_excludes_laptop_and_loopback():
    log = ('INFO:     192.168.0.57:51234 - "GET /api/v1/status HTTP/1.1" 200 OK\n'
           'INFO:     192.168.0.104:50000 - "GET /api/v1/status HTTP/1.1" 200 OK\n'
           'INFO:     127.0.0.1:50001 - "GET /api/v1/status HTTP/1.1" 200 OK\n'
           'INFO:     192.168.0.80:40000 - "POST /api/v1/telemetry HTTP/1.1" 200 OK\n')
    assert nh.phone_requests(log) == 1


def test_parked_ok():
    assert nh.parked_ok("[stm32f4x.cpu] halted due to debug-request, current mode: Thread", 0)
    assert not nh.parked_ok("[stm32f4x.cpu] halted due to debug-request", 1)
    assert not nh.parked_ok("Error: init mode failed", 0)


def test_logtail_waits_for_complete_line(tmp_path):
    p = tmp_path / "serial.log"
    p.write_text("2026-11-19T01:00:00.000+00:00\t[1] #HEALTH,uptime_ms=1\n2026-11-19T01:00:01.000+00:00\t[2] #HEA",
                 encoding="utf-8")
    t = sc.LogTail(p)
    assert t.since(0, "#HEALTH") == ["[1] #HEALTH,uptime_ms=1"]
    with open(p, "a", encoding="utf-8") as f:
        f.write("LTH,uptime_ms=2\n")
    assert t.since(0, "#HEALTH")[-1] == "[2] #HEALTH,uptime_ms=2"


def test_refuses_without_exact_approval(monkeypatch):
    import pytest
    monkeypatch.setattr(sys, "argv", ["night_hw03.py", "--approved", "yes", "--session", "x123"])
    with pytest.raises(SystemExit):
        nh.main()
