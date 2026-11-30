"""Firmware TLS/HTTP client (src/net/tls_client.c + Mbed TLS 3.6.8, host build) against the real
backend over loopback HTTPS. Credentials are throw-away; data is SYNTHETIC; HOST evidence only.

Cases: valid CA + token -> 200 and keep-alive second request; wrong token -> 401 over TLS;
untrusted CA -> handshake fails with a verification flag; wrong expected host/IP -> fails.
Writes evidence/offline/tls_host_client.json (heap peak, handshake time on the host CPU).
"""
import json
import pathlib
import subprocess

from conftest import ROOT, build

EXE = None


def client(srv, ca=None, host="127.0.0.1", token=None):
    global EXE
    EXE = EXE or build("tls_https_client", [ROOT / "tests" / "host" / "tls_https_client.c"])
    p = subprocess.run([str(EXE), "127.0.0.1", str(srv["port"]), str(ca or srv["ca"]), host, token or srv["token"],
                        str(srv["body"])], capture_output=True, text=True, timeout=60)
    return json.loads(p.stdout.strip().splitlines()[-1])


RESULTS = {}


def test_valid_ca_and_token(server):
    r = client(server)
    RESULTS["valid"] = r
    assert r["init"] == 0 and r["handshake"] == 0 and r["verify_flags"] == 0
    assert r["status"] == 200 and "stored_through" in r["resp"]
    assert r["status_keepalive"] == 200                         # same TLS session reused
    assert r["heap_leak_after_free"] == 0


def test_wrong_token_rejected_over_tls(server):
    r = client(server, token="not-the-token")
    RESULTS["wrong_token"] = r
    assert r["handshake"] == 0 and r["status"] == 401


def test_untrusted_ca_fails_handshake(server):
    r = client(server, ca=server["other_ca"])
    RESULTS["untrusted_ca"] = r
    assert r["handshake"] != 0 and r["verify_flags"] != 0 and r["status"] == 0


def test_wrong_host_fails_handshake(server):
    r = client(server, host="192.0.2.10")
    RESULTS["wrong_host"] = r
    assert r["handshake"] != 0 and r["verify_flags"] != 0


def test_write_evidence():
    out = ROOT / "evidence" / "offline" / "tls_host_client.json"
    out.write_text(json.dumps({"note": "host build of firmware TLS code (Mbed TLS 3.6.8) vs real backend on loopback; "
                                       "synthetic data; timings are host-CPU, not STM32", "results": RESULTS}, indent=2) + "\n")
    assert RESULTS
