"""Tests for tools/hw/probe_readonly.py with MOCKED ports and OpenOCD output (no hardware)."""
import pathlib
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "hw"))
import probe_readonly as pr  # noqa: E402

ST = {"device": "COM9", "description": "STLink Virtual COM Port", "vid": "0483", "pid": "374B", "is_stlink": True}
BT = {"device": "COM4", "description": "Bluetooth", "vid": "", "pid": "", "is_stlink": False}

GOOD = """Info : STLINK V2J45M30 (API v2) VID:PID 0483:374B
Info : stm32f4x.cpu: hardware has 6 breakpoints, 4 watchpoints
0xe0042000: 10076413
0x1fff7a22: 0400
0x1fff7a10: 003a0045 3532510d 32333738
0x08000000: ffffffff ffffffff ffffffff ffffffff
0x1fffc000: 0faaec0c 0fff0000
shutdown command invoked
"""


def ev(ports=(ST, BT), rc=0, text=GOOD):
    return pr.evaluate(list(ports), rc, text)


def test_good_output_passes():
    r = ev()
    assert r["pass"], r["checks"]
    assert r["dev_id"] == "0x413" and r["rev_id"] == "0x1007" and r["flash_kb"] == 1024


@pytest.mark.parametrize("ports,check", [((BT,), "P1_exactly_one_stlink_vcp"),
                                         ((ST, dict(ST, device="COM10")), "P1_exactly_one_stlink_vcp")])
def test_zero_or_two_stlink_ports_stop(ports, check):
    r = ev(ports=ports)
    assert not r["checks"][check] and not r["pass"]


@pytest.mark.parametrize("rc", [1, None, -1])
def test_nonzero_or_missing_openocd_rc_stops(rc):
    r = ev(rc=rc)
    assert not r["checks"]["P2_openocd_rc_zero"] and not r["pass"]


@pytest.mark.parametrize("drop", ["0xe0042000", "0x1fff7a22", "0x1fff7a10", "0x08000000"])
def test_missing_required_read_stops(drop):
    text = "\n".join(l for l in GOOD.splitlines() if not l.startswith(drop))
    r = ev(text=text)
    assert not r["checks"]["P3_required_reads_parsed"] and not r["pass"]


def test_missing_option_bytes_is_informational_only():
    text = "\n".join(l for l in GOOD.splitlines() if not l.startswith("0x1fffc000"))
    assert ev(text=text)["pass"]


@pytest.mark.parametrize("head", ["ffffffff ffffffff ffffffff",                 # three words
                                  "ffffffff ffffffff ffffffff ffffffff ffffffff",  # five words
                                  "20020000 08000189 08000c95 08000c97",          # programmed
                                  "ffffffff ffffffff ffffffff fffffffe"])         # one bit programmed
def test_header_sample_must_be_exactly_four_erased_words(head):
    text = GOOD.replace("0x08000000: ffffffff ffffffff ffffffff ffffffff", "0x08000000: " + head)
    r = ev(text=text)
    assert not r["checks"]["P6_header_sample_erased"] and not r["pass"]


def test_wrong_device_or_flash_size_stops():
    assert not ev(text=GOOD.replace("10076413", "10076419"))["pass"]        # dev 0x419 (F42x/43x)
    assert not ev(text=GOOD.replace("0x1fff7a22: 0400", "0x1fff7a22: 0200"))["pass"]   # 512 KB


def test_garbage_and_error_output_stops():
    assert not ev(rc=1, text="Error: open failed\n")["pass"]
    assert not ev(text="")["pass"]


def test_main_does_not_run_openocd_without_exactly_one_port(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(pr, "list_stlink_ports", lambda: [BT])
    monkeypatch.setattr(pr, "run", lambda *a, **k: calls.append(a))
    monkeypatch.setattr(pr, "evidence_dir", lambda kind: tmp_path)
    monkeypatch.setattr(pr, "PREFLIGHT", tmp_path / "preflight_latest.json")
    (tmp_path / "preflight_latest.json").write_text('{"stale": true}')
    assert pr.main([]) == 1
    assert calls == []                                       # OpenOCD never started
    assert not (tmp_path / "preflight_latest.json").exists()  # stale PASS removed


def test_main_writes_preflight_only_on_pass(tmp_path, monkeypatch):
    monkeypatch.setattr(pr, "list_stlink_ports", lambda: [ST])
    monkeypatch.setattr(pr, "evidence_dir", lambda kind: tmp_path)
    monkeypatch.setattr(pr, "PREFLIGHT", tmp_path / "preflight_latest.json")
    monkeypatch.setattr(pr, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, GOOD, ""))
    assert pr.main([]) == 0 and (tmp_path / "preflight_latest.json").exists()
    monkeypatch.setattr(pr, "run", lambda *a, **k: subprocess.CompletedProcess(a, 1, GOOD, ""))
    assert pr.main([]) == 1 and not (tmp_path / "preflight_latest.json").exists()


def test_main_openocd_exception_stops(tmp_path, monkeypatch):
    def boom(*a, **k):
        raise subprocess.TimeoutExpired("openocd", 60)
    monkeypatch.setattr(pr, "list_stlink_ports", lambda: [ST])
    monkeypatch.setattr(pr, "evidence_dir", lambda kind: tmp_path)
    monkeypatch.setattr(pr, "PREFLIGHT", tmp_path / "preflight_latest.json")
    monkeypatch.setattr(pr, "run", boom)
    assert pr.main([]) == 1 and not (tmp_path / "preflight_latest.json").exists()


def test_openocd_transport_matches_platformio_upload():
    """HW-01 rev 2 stopped because 'hla_swd' is not offered by the st-link driver in
    tool-openocd 0.12; PlatformIO's upload uses 'transport select swd' (platform.py)."""
    cmd = pr.openocd_cmd()
    i = cmd.index("transport select swd")
    assert cmd[i - 1] == "-c" and "transport select hla_swd" not in cmd
    assert cmd.index("interface/stlink.cfg") < i < cmd.index("target/stm32f4x.cfg")
    assert "init" in cmd and not any(c.startswith(("reset", "halt", "flash", "program")) and c != "reset_config none"
                                     for c in cmd)
    pio = pathlib.Path.home() / ".platformio" / "platforms" / "ststm32" / "platform.py"
    if pio.exists():
        assert '"transport select swd"' in pio.read_text(encoding="utf-8")


# ---- HW-02 profile: recognise the installed HW-01 proof firmware --------------------
PROOF_TEXT = GOOD.replace("0x08000000: ffffffff ffffffff ffffffff ffffffff",
                          "0x08000000: 20020000 08004331 08001ec5 08001dc1") + \
    "0x08008000: ffffffff ffffffff ffffffff ffffffff\n0x0800c000: ffffffff ffffffff ffffffff ffffffff\n"


def proof_dump(markers=pr.PROOF_MARKERS, size=pr.PROOF_IMAGE_BYTES):
    body = b"\x00".join(markers)
    return body + b"\xaa" * (size - len(body))


def pev(text=PROOF_TEXT, dump=None, rc=0):
    return pr.evaluate([ST], rc, text, "proof-hw01", proof_dump() if dump is None else dump)


def test_proof_profile_passes_with_installed_proof():
    r = pev()
    assert r["pass"], r["checks"]


def test_proof_profile_rejects_erased_header():
    assert not pev(text=GOOD + "0x08008000: ffffffff ffffffff ffffffff ffffffff\n"
                               "0x0800c000: ffffffff ffffffff ffffffff ffffffff\n")["pass"]


def test_proof_profile_rejects_wrong_vectors():
    assert not pev(text=PROOF_TEXT.replace("20020000 08004331", "20020000 08014331"))["pass"]   # reset outside image
    assert not pev(text=PROOF_TEXT.replace("20020000 08004331", "2001fff0 08004331"))["pass"]   # other SP
    assert not pev(text=PROOF_TEXT.replace("20020000 08004331", "20020000 08004330"))["pass"]   # not Thumb


def test_proof_profile_rejects_missing_marker_or_short_dump():
    assert not pev(dump=proof_dump(markers=(b"bm-proof", b"0.1.0", b"Nov 18 2026", b"21:00:00")))["pass"]
    assert not pev(dump=proof_dump()[:-1])["pass"]
    assert not pr.evaluate([ST], 0, PROOF_TEXT, "proof-hw01", None)["pass"]


def test_proof_profile_requires_sector2_3_samples_erased():
    assert not pev(text=PROOF_TEXT.replace("0x08008000: ffffffff", "0x08008000: 00000000"))["pass"]
    assert not pev(text=PROOF_TEXT.replace("0x0800c000: ffffffff ffffffff ffffffff ffffffff\n", ""))["pass"]


def test_proof_profile_command_reads_and_dumps_only():
    cmd = pr.openocd_cmd("proof-hw01", pathlib.Path("C:/x y/f.bin"))
    assert "mdw 0x08008000 4" in cmd and "mdw 0x0800C000 4" in cmd
    assert "dump_image {C:/x y/f.bin} 0x08000000 18664" in cmd
    assert not any(c.split()[0] in ("reset", "halt", "flash", "program", "mww", "mwb", "mwh") for c in cmd
                   if isinstance(c, str) and c and not c.startswith(("-", "C:", "/")) and " " in c and
                   c != "reset_config none" and not c.startswith("transport"))


# ---- HW-03 profile: the exact HW-02 main image must be installed ----------------------
def test_main_hw02_profile_byte_compare(tmp_path, monkeypatch):
    ref = bytes(range(256)) * 8
    binf = tmp_path / "main.bin"
    binf.write_bytes(ref)
    monkeypatch.setattr(pr, "MAIN_HW02_BIN", binf)
    nl = chr(10)
    text = PROOF_TEXT + "0x08010000: ffffffff ffffffff ffffffff ffffffff" + nl + \
        "0x08020000: ffffffff ffffffff ffffffff ffffffff" + nl
    assert pr.evaluate([ST], 0, text, "main-hw02", ref)["pass"]
    assert not pr.evaluate([ST], 0, text, "main-hw02", ref[:-1] + bytes([ref[-1] ^ 1]))["pass"]   # one byte differs
    assert not pr.evaluate([ST], 0, text.replace("0x08020000: ffffffff", "0x08020000: 00000000"), "main-hw02", ref)["pass"]
    monkeypatch.setattr(pr, "MAIN_HW02_BIN", tmp_path / "missing.bin")
    assert not pr.evaluate([ST], 0, text, "main-hw02", ref)["pass"]


# ---- HW-04 profile: the exact HW-03 netmute image must be installed ----------------------
def test_netmute_hw03_profile_byte_compare(tmp_path, monkeypatch):
    ref = bytes(range(256)) * 8
    binf = tmp_path / "netmute.bin"
    binf.write_bytes(ref)
    monkeypatch.setattr(pr, "NETMUTE_HW03_BIN", binf)
    nl = chr(10)
    text = PROOF_TEXT + "0x08040000: ffffffff ffffffff ffffffff ffffffff" + nl
    assert pr.evaluate([ST], 0, text, "netmute-hw03", ref)["pass"]
    assert not pr.evaluate([ST], 0, text, "netmute-hw03", ref[:-1] + bytes([ref[-1] ^ 1]))["pass"]   # one byte differs
    assert not pr.evaluate([ST], 0, text, "netmute-hw03", ref[:-1])["pass"]                          # short dump
    assert not pr.evaluate([ST], 0, text, "netmute-hw03", None)["pass"]                              # no dump
    assert not pr.evaluate([ST], 0, text.replace("0x08040000: ffffffff", "0x08040000: 00000000"),
                           "netmute-hw03", ref)["pass"]
    monkeypatch.setattr(pr, "NETMUTE_HW03_BIN", tmp_path / "missing.bin")
    assert not pr.evaluate([ST], 0, text, "netmute-hw03", ref)["pass"]


def test_netmute_hw03_archive_is_the_pinned_hw03_bin():
    import hashlib
    want = "bc54c3e6a29a5a97dbdfc97cb91f2efc6c9be14b470c60c471fcea968f41b864"
    assert hashlib.sha256(pr.NETMUTE_HW03_BIN.read_bytes()).hexdigest() == want


# ---- HW-05 profile (no upload): the exact HW-04 image must be installed ------------------
def test_netmute_hw04_profile_byte_compare(tmp_path, monkeypatch):
    import hashlib
    ref = bytes(range(256)) * 9
    binf = tmp_path / "netmute_hw04.bin"
    binf.write_bytes(ref)
    monkeypatch.setattr(pr, "NETMUTE_HW04_BIN", binf)
    monkeypatch.setattr(pr, "NETMUTE_HW04_SHA256", hashlib.sha256(ref).hexdigest())
    nl = chr(10)
    text = PROOF_TEXT + "0x08040000: ffffffff ffffffff ffffffff ffffffff" + nl
    assert pr.evaluate([ST], 0, text, "netmute-hw04", ref)["pass"]
    assert not pr.evaluate([ST], 0, text, "netmute-hw04", ref[:-1] + bytes([ref[-1] ^ 1]))["pass"]
    assert not pr.evaluate([ST], 0, text, "netmute-hw04", ref[:-1])["pass"]
    assert not pr.evaluate([ST], 0, text, "netmute-hw04", None)["pass"]
    assert not pr.evaluate([ST], 0, text.replace("0x08040000: ffffffff", "0x08040000: 00000000"),
                           "netmute-hw04", ref)["pass"]
    monkeypatch.setattr(pr, "NETMUTE_HW04_SHA256", "0" * 64)                 # archive altered -> stop
    assert not pr.evaluate([ST], 0, text, "netmute-hw04", ref)["pass"]


def test_netmute_hw04_archive_is_the_pinned_hw04_bin():
    import hashlib
    assert pr.NETMUTE_HW04_SHA256 == "9af524a4a9dc1bd6e05c16907c8b2a0b8d87d9746d06d4fa45759924ab58e0a7"
    assert hashlib.sha256(pr.NETMUTE_HW04_BIN.read_bytes()).hexdigest() == pr.NETMUTE_HW04_SHA256


def test_netmute_hw04_profile_reads_and_dumps_only():
    cmd = " ".join(pr.openocd_cmd("netmute-hw04", pathlib.Path("x.bin")))
    assert "dump_image" in cmd and "mdw 0x08040000 4" in cmd and "reset_config none" in cmd
    for bad in ("reset run", "reset halt", " halt", "flash write", "program", "erase", "mww", "load_image"):
        assert bad not in cmd, bad


# ---- HW-09 proposal (no upload): the exact HW-08 netfeat_c3 capture image must still be installed ----------
def test_netfeat_hw08_profile_byte_compare(tmp_path, monkeypatch):
    import hashlib
    ref = bytes(range(256)) * 7
    binf = tmp_path / "netfeat_hw08.bin"
    binf.write_bytes(ref)
    monkeypatch.setattr(pr, "NETFEAT_HW08_BIN", binf)
    monkeypatch.setattr(pr, "NETFEAT_HW08_SHA256", hashlib.sha256(ref).hexdigest())
    text = PROOF_TEXT + "0x08040000: ffffffff ffffffff ffffffff ffffffff" + chr(10)
    assert pr.evaluate([ST], 0, text, "netfeat-hw08", ref)["pass"]
    assert not pr.evaluate([ST], 0, text, "netfeat-hw08", ref[:-1] + bytes([ref[-1] ^ 1]))["pass"]
    assert not pr.evaluate([ST], 0, text, "netfeat-hw08", ref[:-1])["pass"]
    assert not pr.evaluate([ST], 0, text, "netfeat-hw08", None)["pass"]
    assert not pr.evaluate([ST], 0, text.replace("0x08040000: ffffffff", "0x08040000: 00000000"),
                           "netfeat-hw08", ref)["pass"]
    monkeypatch.setattr(pr, "NETFEAT_HW08_SHA256", "0" * 64)                 # archive altered -> stop
    assert not pr.evaluate([ST], 0, text, "netfeat-hw08", ref)["pass"]


def test_netfeat_hw08_archive_is_the_pinned_hw08_bin():
    import hashlib
    import json
    pin = json.loads((ROOT / "evidence" / "hardware" / "prepared_HW-08.json").read_text())
    assert pr.NETFEAT_HW08_SHA256 == pin["bin_sha256"]
    data = pr.NETFEAT_HW08_BIN.read_bytes()
    assert len(data) == pin["bin_bytes"] and hashlib.sha256(data).hexdigest() == pr.NETFEAT_HW08_SHA256


def test_netfeat_hw08_profile_reads_and_dumps_only_and_authorises_no_upload():
    cmd = " ".join(pr.openocd_cmd("netfeat-hw08", pathlib.Path("x.bin")))
    assert "dump_image" in cmd and "mdw 0x08040000 4" in cmd and "reset_config none" in cmd
    for bad in ("reset run", "reset halt", " halt", "flash write", "program", "erase", "mww", "load_image"):
        assert bad not in cmd, bad
    sys.path.insert(0, str(ROOT / "tools" / "build"))
    import upload_guard as ug
    assert "netfeat-hw08" not in ug.BATCH_PROFILE.values()
