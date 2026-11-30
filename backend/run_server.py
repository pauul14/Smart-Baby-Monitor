"""Run the backend over HTTPS on the LAN (TLS 1.2+ only, certificate from tools/provision.py).

Usage (project root):  .venv\\Scripts\\python backend\\run_server.py [--config backend\\config.local.toml]
Windows may ask whether Python may accept connections on private networks; allowing it
is a firewall change the user must approve (see RESUME.md).
"""
from __future__ import annotations

import argparse
import pathlib
import ssl
import sys

import uvicorn

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from app.config import load  # noqa: E402
from app.main import create_app  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    a = ap.parse_args()
    s = load(a.config)
    if not (s.tls_cert and s.tls_key and s.tls_cert.exists() and s.tls_key.exists()):
        print("TLS certificate/key missing: run tools/provision.py first. Plain HTTP is not offered.")
        return 2
    app = create_app(s)
    uvicorn.run(app, host=s.host, port=s.port, ssl_certfile=str(s.tls_cert), ssl_keyfile=str(s.tls_key),
                ssl_version=ssl.PROTOCOL_TLS_SERVER, ssl_ciphers="ECDHE+AESGCM:ECDHE+CHACHA20",
                log_level="info", access_log=True,
                # The board posts every 5 s over one kept-alive TLS connection; uvicorn's default 5 s idle timeout
                # closed it just as the next post went out (HW-03: every 2nd post failed with -30848 close_notify).
                timeout_keep_alive=30)
    return 0


if __name__ == "__main__":
    sys.exit(main())
