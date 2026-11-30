"""Offline self-test: provision into a temp root, start the HTTPS backend on 127.0.0.1,
and check TLS + auth behaviour from a client. Loopback only (no firewall change).
All data is SYNTHETIC. Writes evidence/offline/backend_tls_selftest.json.
"""
from __future__ import annotations

import json
import os
import pathlib
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time

import httpx
import uvicorn

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.config import load  # noqa: E402
from app.main import create_app  # noqa: E402


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def main() -> int:
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="bm_tls_"))
    port = free_port()
    env = {**os.environ, "BM_WIFI_SSID": "SYNTHETIC-SSID", "BM_WIFI_PASS": "synthetic-pass-123"}
    subprocess.run([sys.executable, str(ROOT / "tools" / "provision.py"), "--server-ip", "127.0.0.1",
                    "--port", str(port), "--out", str(tmp / "secrets"), "--root", str(tmp)], env=env, check=True)
    cfg = tmp / "backend" / "config.local.toml"
    cfg.write_text(cfg.read_text().replace('host = "0.0.0.0"', 'host = "127.0.0.1"'))
    s = load(cfg)
    tokens = dict(l.split("=", 1) for l in (tmp / "secrets" / "tokens.txt").read_text().splitlines())
    server = uvicorn.Server(uvicorn.Config(create_app(s), host="127.0.0.1", port=port, log_level="warning",
                                           ssl_certfile=str(s.tls_cert), ssl_keyfile=str(s.tls_key),
                                           ssl_ciphers="ECDHE+AESGCM:ECDHE+CHACHA20"))
    th = threading.Thread(target=server.run, daemon=True)
    th.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    base = f"https://127.0.0.1:{port}"
    ca = str(tmp / "secrets" / "ca.crt.pem")
    res = {"synthetic": True, "checks": {}}
    c = res["checks"]
    try:
        with httpx.Client(verify=ca, timeout=5) as cl:
            c["health_over_tls_with_pinned_ca"] = cl.get(base + "/api/v1/health").status_code == 200
            body = {"v": 1, "device_id": "rtspark-01", "boot_id": 1, "uptime_ms": 5000,
                    "status": {"state": "normal", "fw": "selftest"},
                    "events": [{"seq": 1, "uptime_ms": 4000, "type": "test_alarm", "value": 1}]}
            r = cl.post(base + "/api/v1/device/telemetry", json=body,
                        headers={"Authorization": "Bearer " + tokens["device_token"]})
            c["device_post_ok"] = r.status_code == 200 and r.json()["stored_through"] == 1
            c["wrong_token_rejected"] = cl.post(base + "/api/v1/device/telemetry", json=body,
                                                headers={"Authorization": "Bearer nope"}).status_code == 401
            a = cl.get(base + "/api/v1/alerts", headers={"Authorization": "Bearer " + tokens["app_token"]})
            c["app_reads_alert"] = a.status_code == 200 and a.json()["items"][0]["kind"] == "test"
        try:
            httpx.get(base + "/api/v1/health", verify=True, timeout=5)     # system CAs: must fail
            c["untrusted_ca_rejected"] = False
        except httpx.ConnectError:
            c["untrusted_ca_rejected"] = True
        try:
            httpx.get(f"http://127.0.0.1:{port}/api/v1/health", timeout=5)
            c["plain_http_refused"] = False
        except (httpx.RemoteProtocolError, httpx.ReadError, httpx.ConnectError):
            c["plain_http_refused"] = True
        ctx = ssl.create_default_context(cafile=ca)
        ctx.maximum_version = ssl.TLSVersion.TLSv1_2
        ctx.set_ciphers("ECDHE-ECDSA-AES128-GCM-SHA256")       # the suite the MCU will offer
        with socket.create_connection(("127.0.0.1", port), timeout=5) as raw, \
                ctx.wrap_socket(raw, server_hostname="127.0.0.1") as tls:
            res["mcu_suite_negotiated"] = [tls.version(), tls.cipher()[0]]
            c["tls12_ecdhe_ecdsa_aes128gcm_available"] = tls.cipher()[0] == "ECDHE-ECDSA-AES128-GCM-SHA256"
    finally:
        server.should_exit = True
        th.join(timeout=5)
    res["pass"] = all(c.values())
    out = ROOT / "evidence" / "offline" / "backend_tls_selftest.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, indent=2) + "\n")
    print(json.dumps(res, indent=2))
    return 0 if res["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
