"""Tests for tools/build/upload_guard.py decision logic (no hardware)."""
import datetime as dt
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "build"))
import upload_guard as ug  # noqa: E402

NOW = dt.datetime(2026, 11, 18, 12, 0, tzinfo=dt.timezone.utc)
FRESH = {"utc": (NOW - dt.timedelta(minutes=5)).isoformat()}


def test_allowed_only_with_batch_env_and_fresh_preflight():
    assert ug.decide("HW-01", "proof", FRESH, NOW)[0]


def test_refusals():
    assert not ug.decide(None, "proof", FRESH, NOW)[0]
    assert not ug.decide("HW-9", "proof", FRESH, NOW)[0]
    assert not ug.decide("HW-01", "main", FRESH, NOW)[0]                    # batch does not cover env
    assert not ug.decide("HW-01", "proof", None, NOW)[0]                    # no PASS preflight
    old = {"utc": (NOW - dt.timedelta(minutes=21)).isoformat()}
    assert not ug.decide("HW-01", "proof", old, NOW)[0]                     # stale
    future = {"utc": (NOW + dt.timedelta(minutes=2)).isoformat()}
    assert not ug.decide("HW-01", "proof", future, NOW)[0]                  # clock nonsense
    assert not ug.decide("HW-01", "proof", {"utc": "garbage"}, NOW)[0]
    assert not ug.decide("HW-01", "proof", {}, NOW)[0]


def test_synthetic_preflight_only_for_no_hardware_batch():
    syn = dict(FRESH, synthetic=True)
    assert not ug.decide("HW-01", "proof", syn, NOW)[0]
    assert ug.decide("TEST-NOHW", "guardtest", syn, NOW)[0]


def test_batch_requires_matching_preflight_profile():
    assert ug.decide("HW-02", "main", dict(FRESH, profile="proof-hw01"), NOW)[0]
    assert not ug.decide("HW-02", "main", dict(FRESH, profile="erased"), NOW)[0]
    assert not ug.decide("HW-02", "main", FRESH, NOW)[0]                 # legacy record = erased profile
    assert not ug.decide("HW-01", "proof", dict(FRESH, profile="proof-hw01"), NOW)[0]


def test_hw03_requires_matching_image_pin():
    pin = {"env": "netfeat", "elf_sha256": "a" * 64}
    assert ug.check_pin("HW-03", "netfeat", "a" * 64, pin)[0]
    assert not ug.check_pin("HW-03", "netfeat", "b" * 64, pin)[0]          # rebuilt / different image
    assert not ug.check_pin("HW-03", "netfeat", None, pin)[0]              # no ELF
    assert not ug.check_pin("HW-03", "netfeat", "a" * 64, None)[0]         # no pin file
    assert not ug.check_pin("HW-03", "net", "a" * 64, pin)[0]              # pin for another env
    assert ug.check_pin("HW-02", "main", "c" * 64, None)[0]                # earlier batches unaffected


def test_hw04_needs_netmute_hw03_preflight_and_its_own_pin():
    assert ug.decide("HW-04", "netmute", dict(FRESH, profile="netmute-hw03"), NOW)[0]
    assert not ug.decide("HW-04", "netmute", dict(FRESH, profile="main-hw02"), NOW)[0]     # HW-03 profile
    assert not ug.decide("HW-04", "netfeat", dict(FRESH, profile="netmute-hw03"), NOW)[0]  # env not covered
    pin = {"env": "netmute", "elf_sha256": "c" * 64}
    assert ug.check_pin("HW-04", "netmute", "c" * 64, pin)[0]
    assert not ug.check_pin("HW-04", "netmute", "7542b19e" + "0" * 56, pin)[0]           # old HW-03 image
    assert not ug.check_pin("HW-04", "netmute", "c" * 64, None)[0]


def test_hw05_is_a_no_upload_batch():
    # HW-05 (microphone retest on the installed HW-04 image) must never authorise an upload, whatever the preflight
    for env in ("netmute", "net", "netfeat", "main", "proof"):
        for prof in ("netmute-hw04", "netmute-hw03", "erased"):
            assert not ug.decide("HW-05", env, dict(FRESH, profile=prof), NOW)[0]
    # the executed HW-04 batch cannot be reused on the board as it is now (flash = HW-04 image -> netmute-hw04 preflight)
    assert not ug.decide("HW-04", "netmute", dict(FRESH, profile="netmute-hw04"), NOW)[0]


def test_hw08_capture_image_needs_hw04_preflight_and_its_own_pin():
    assert ug.decide("HW-08", "netfeat_c3", dict(FRESH, profile="netmute-hw04"), NOW)[0]
    assert not ug.decide("HW-08", "netmute", dict(FRESH, profile="netmute-hw04"), NOW)[0]      # baseline env not covered
    assert not ug.decide("HW-08", "netfeat_c3", dict(FRESH, profile="netmute-hw03"), NOW)[0]   # wrong flash state
    pin = {"env": "netfeat_c3", "elf_sha256": "d" * 64}
    assert ug.check_pin("HW-08", "netfeat_c3", "d" * 64, pin)[0]
    assert not ug.check_pin("HW-08", "netfeat_c3", "63b2be03" + "0" * 56, pin)[0]
    assert not ug.check_pin("HW-08", "netfeat_c3", "d" * 64, None)[0]
