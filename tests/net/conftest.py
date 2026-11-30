"""Shared fixtures for host network tests: throw-away credentials, real backend over loopback
HTTPS, and host builds of the firmware TLS code (Mbed TLS 3.6.8). SYNTHETIC data only."""
import json
import os
import pathlib
import socket
import subprocess
import sys
import tempfile
import threading
import time

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
PIO = pathlib.Path(os.environ.get("PLATFORMIO_CORE_DIR", pathlib.Path.home() / ".platformio"))
GCC = PIO / "packages" / "toolchain-gccmingw32" / "bin" / "gcc.exe"
LIB = sorted((ROOT / "lib" / "mbedtls" / "library").glob("*.c")) + [ROOT / "src" / "net" / "tls_client.c",
                                                                    ROOT / "src" / "common" / "mini_printf.c"]
HDRS = [ROOT / "src" / "net" / "bm_mbedtls_config.h", ROOT / "src" / "net" / "tls_client.h", ROOT / "src" / "core" / "bm_core.h"]


def build(name: str, extra: list) -> pathlib.Path:
    """Compile the Mbed TLS library + TLS client once (object cache) and link `name`.exe with `extra` sources."""
    EXE = ROOT / ".pio" / "host" / f"{name}.exe"
    SRCS = LIB + [pathlib.Path(p) for p in extra]
    newest = max(p.stat().st_mtime for p in SRCS + HDRS)
    if EXE.exists() and EXE.stat().st_mtime >= newest:
        return EXE
    obj = ROOT / ".pio" / "host" / "tlsobj"
    obj.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "PATH": str(GCC.parent) + os.pathsep + os.environ["PATH"]}
    flags = ["-std=gnu99", "-O2", "-Wall", "-msse2", "-mfpmath=sse", '-DMBEDTLS_CONFIG_FILE="bm_mbedtls_config.h"',
             "-I", str(ROOT / "src/net"), "-I", str(ROOT / "lib/mbedtls/include"), "-I", str(ROOT / "lib/mbedtls/library"),
             "-I", str(ROOT / "src/common"), "-I", str(ROOT / "src/core")]
    objs = []
    for s in SRCS:
        o = obj / (s.stem + ".o")
        if not o.exists() or o.stat().st_mtime < max(s.stat().st_mtime, max(h.stat().st_mtime for h in HDRS)):
            subprocess.run([str(GCC), *flags, "-c", str(s), "-o", str(o)], check=True, env=env)
        objs.append(str(o))
    subprocess.run([str(GCC), *objs, "-o", str(EXE), "-lws2_32"], check=True, env=env)
    return EXE


@pytest.fixture(scope="session")
def server():
    import uvicorn
    from app.config import load
    from app.main import create_app
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="bm_tlsc_"))
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    env = {**os.environ, "BM_WIFI_SSID": "SYNTHETIC", "BM_WIFI_PASS": "synthetic-pass"}
    subprocess.run([sys.executable, str(ROOT / "tools" / "provision.py"), "--server-ip", "127.0.0.1", "--port", str(port),
                    "--out", str(tmp / "secrets"), "--root", str(tmp)], env=env, check=True, capture_output=True)
    cfg = tmp / "backend" / "config.local.toml"
    cfg.write_text(cfg.read_text().replace('host = "0.0.0.0"', 'host = "127.0.0.1"'))
    st = load(cfg)
    srv = uvicorn.Server(uvicorn.Config(create_app(st), host="127.0.0.1", port=port, log_level="warning",
                                        ssl_certfile=str(st.tls_cert), ssl_keyfile=str(st.tls_key),
                                        ssl_ciphers="ECDHE+AESGCM:ECDHE+CHACHA20"))
    th = threading.Thread(target=srv.run, daemon=True)
    th.start()
    for _ in range(100):
        if srv.started:
            break
        time.sleep(0.05)
    tokens = dict(l.split("=", 1) for l in (tmp / "secrets" / "tokens.txt").read_text().splitlines())
    body = tmp / "body.json"
    body.write_text(json.dumps({"v": 1, "device_id": "rtspark-01", "boot_id": 9, "uptime_ms": 5000,
                                "status": {"state": "normal", "fw": "hosttest"},
                                "events": [{"seq": 1, "uptime_ms": 4000, "type": "test_alarm", "value": 1}]}))
    # a second, unrelated CA for the negative case
    other = pathlib.Path(tempfile.mkdtemp(prefix="bm_tlsc2_"))
    subprocess.run([sys.executable, str(ROOT / "tools" / "provision.py"), "--server-ip", "127.0.0.1", "--out",
                    str(other / "secrets"), "--root", str(other)], env=env, check=True, capture_output=True)
    yield {"port": port, "ca": tmp / "secrets" / "ca.crt.pem", "other_ca": other / "secrets" / "ca.crt.pem",
           "token": tokens["device_token"], "app_token": tokens["app_token"], "body": body}
    srv.should_exit = True
    th.join(timeout=5)


