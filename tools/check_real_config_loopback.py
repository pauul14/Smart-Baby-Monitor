"""Pre-HW-03 check of the REAL provisioned backend configuration, loopback only.

Starts the backend with backend/config.local.toml, the real server certificate and token hashes, but
bound to 127.0.0.1 on a free port (no LAN listener, so no firewall prompt) and with a throw-away
database in a temp directory (backend/data stays untouched). A client that trusts ONLY
secrets/ca.crt.pem then checks TLS + auth. Tokens are read locally and never printed or stored.
Writes evidence/offline/backend_real_config_loopback.json.
"""
from __future__ import annotations

import dataclasses
import datetime as dt
import json
import pathlib
import socket
import ssl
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


def tokens() -> dict[str, str]:
    out = {}
    for line in (ROOT / "secrets" / "tokens.txt").read_text(encoding="utf-8").splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def main() -> int:
    s = load(ROOT / "backend" / "config.local.toml")
    s_port = s.port
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="bm_real_"))
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    s = dataclasses.replace(s, host="127.0.0.1", port=port, db_path=tmp / "monitor.sqlite3")
    cfg = uvicorn.Config(create_app(s), host="127.0.0.1", port=port, ssl_certfile=str(s.tls_cert),
                         ssl_keyfile=str(s.tls_key), ssl_ciphers="ECDHE+AESGCM:ECDHE+CHACHA20", log_level="warning")
    srv = uvicorn.Server(cfg)
    th = threading.Thread(target=srv.run, daemon=True)
    th.start()
    for _ in range(100):
        if srv.started:
            break
        time.sleep(0.1)
    ctx = ssl.create_default_context(cafile=str(ROOT / "secrets" / "ca.crt.pem"))
    base = f"https://127.0.0.1:{port}"
    tok = tokens()
    res: dict = {}
    with httpx.Client(verify=ctx, timeout=5) as c:
        r = c.get(base + "/api/v1/status", headers={"Authorization": f"Bearer {tok['app_token']}"})
        res["app_token_status_200"] = r.status_code == 200 and "server_time_ms" in r.json()
        res["no_token_401"] = c.get(base + "/api/v1/status").status_code == 401
        res["wrong_token_401"] = c.get(base + "/api/v1/status",
                                       headers={"Authorization": "Bearer wrong"}).status_code == 401
    try:
        with httpx.Client(verify=True, timeout=5) as c:   # system CA store only: must NOT trust the project CA
            c.get(base + "/api/v1/status")
        res["system_store_rejects_project_cert"] = False
    except httpx.ConnectError:
        res["system_store_rejects_project_cert"] = True
    srv.should_exit = True
    th.join(timeout=10)
    rec = {"utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
           "config": "backend/config.local.toml (real, provisioned)", "bound": "127.0.0.1 only",
           "lan_port_in_config": s_port, "db": "temporary (backend/data untouched)", "results": res,
           "pass": all(res.values()),
           "note": "loopback check of the provisioned config; LAN reachability still needs the firewall decision"}
    out = ROOT / "evidence" / "offline" / "backend_real_config_loopback.json"
    out.write_text(json.dumps(rec, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(rec, indent=2))
    return 0 if rec["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
