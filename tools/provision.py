"""Create local, git-ignored credentials for one backend + one device + one app.

Generates (in --out, default secrets/):
  ca.crt.pem / ca.key.pem         private local CA (ECDSA P-256), 2 years
  server.crt.pem / server.key.pem server certificate, SAN = --server-ip (and localhost)
  tokens.txt                      device and app bearer tokens (plaintext; keep private)
and writes:
  backend/config.local.toml       token SHA-256 hashes + TLS paths
  include/bm_secrets.h            device id, token, Wi-Fi credentials, server address, CA PEM
  android/app/src/main/res/raw/bm_ca.pem   CA for the app's network security config

Wi-Fi credentials are read from BM_WIFI_SSID / BM_WIFI_PASS or prompted (password hidden).
Nothing is sent anywhere. Re-running refuses to overwrite unless --force.

Usage (from the project root, with the project venv):
  .venv\\Scripts\\python tools\\provision.py --server-ip 192.168.1.23
"""
from __future__ import annotations

import argparse
import datetime as dt
import getpass
import hashlib
import ipaddress
import os
import pathlib
import secrets
import sys

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _key():
    return ec.generate_private_key(ec.SECP256R1())


def _pem_key(k):
    return k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())


def make_ca(now):
    k = _key()
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "BCA182 Baby Monitor Local CA")])
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(k.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - dt.timedelta(minutes=5))
            .not_valid_after(now + dt.timedelta(days=730))
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(x509.KeyUsage(digital_signature=True, key_cert_sign=True, crl_sign=True,
                                         content_commitment=False, key_encipherment=False, data_encipherment=False,
                                         key_agreement=False, encipher_only=False, decipher_only=False), critical=True)
            .sign(k, hashes.SHA256()))
    return k, cert


def make_server(ca_key, ca_cert, ip: str, now):
    k = _key()
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, ip)])
    san = x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(ip)), x509.DNSName("localhost"),
                                       x509.IPAddress(ipaddress.ip_address("127.0.0.1"))])
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(ca_cert.subject).public_key(k.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - dt.timedelta(minutes=5))
            .not_valid_after(now + dt.timedelta(days=397))
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(san, critical=False)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .sign(ca_key, hashes.SHA256()))
    return k, cert


def c_string(pem: str) -> str:
    return "\n".join(f'    "{line}\\n"' for line in pem.strip().splitlines())


def c_escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace('"', '\\"')


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--server-ip", required=True, help="laptop LAN IPv4 address the board and phone will use")
    ap.add_argument("--port", type=int, default=8443)
    ap.add_argument("--device-id", default="rtspark-01")
    ap.add_argument("--out", default=str(ROOT / "secrets"))
    ap.add_argument("--root", default=str(ROOT), help="project root to write config files into (tests use a temp dir)")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    ipaddress.ip_address(a.server_ip)
    root = pathlib.Path(a.root)
    out = pathlib.Path(a.out)
    targets = [out / "ca.key.pem", root / "backend" / "config.local.toml", root / "include" / "bm_secrets.h"]
    if any(t.exists() for t in targets) and not a.force:
        print("refusing to overwrite existing credentials (use --force to rotate all of them)")
        return 2

    ssid = os.environ.get("BM_WIFI_SSID") or input("Wi-Fi SSID (2.4 GHz, WPA2): ").strip()
    pw = os.environ.get("BM_WIFI_PASS")
    if pw is None:
        pw = getpass.getpass("Wi-Fi password (hidden): ")
    if not (1 <= len(ssid.encode()) <= 32) or not (8 <= len(pw.encode()) <= 32):
        print("SSID must be 1-32 bytes and WPA2 password 8-32 bytes (RW007 limit RT_WLAN_PASSWORD_MAX_LENGTH=32)")
        return 2

    now = dt.datetime.now(dt.timezone.utc)
    ca_key, ca = make_ca(now)
    srv_key, srv = make_server(ca_key, ca, a.server_ip, now)
    dev_tok, app_tok = secrets.token_urlsafe(32), secrets.token_urlsafe(32)

    out.mkdir(parents=True, exist_ok=True)
    ca_pem = ca.public_bytes(serialization.Encoding.PEM).decode()
    (out / "ca.crt.pem").write_text(ca_pem, encoding="ascii")
    (out / "ca.key.pem").write_bytes(_pem_key(ca_key))
    (out / "server.crt.pem").write_bytes(srv.public_bytes(serialization.Encoding.PEM))
    (out / "server.key.pem").write_bytes(_pem_key(srv_key))
    (out / "tokens.txt").write_text(
        f"device_id={a.device_id}\ndevice_token={dev_tok}\napp_token={app_tok}\nserver=https://{a.server_ip}:{a.port}\n",
        encoding="ascii")

    rel = os.path.relpath(out, root / "backend").replace("\\", "/")
    cfg = (root / "backend" / "config.local.toml")
    cfg.parent.mkdir(parents=True, exist_ok=True)
    cfg.write_text(
        "# GENERATED by tools/provision.py - private, git-ignored\n[server]\nhost = \"0.0.0.0\"\n"
        f"port = {a.port}\ntls_cert = \"{rel}/server.crt.pem\"\ntls_key = \"{rel}/server.key.pem\"\n\n"
        "[database]\npath = \"data/monitor.sqlite3\"\n\n[auth]\n"
        f"devices = {{ \"{a.device_id}\" = \"{hashlib.sha256(dev_tok.encode()).hexdigest()}\" }}\n"
        f"app_tokens_sha256 = [\"{hashlib.sha256(app_tok.encode()).hexdigest()}\"]\n\n"
        "[alerts]\ncry_suppress_s = 60\nenv_suppress_s = 300\noffline_after_s = 30\nstale_after_s = 20\n",
        encoding="utf-8")

    hdr = root / "include" / "bm_secrets.h"
    hdr.parent.mkdir(parents=True, exist_ok=True)
    hdr.write_text(
        "/* GENERATED by tools/provision.py - PRIVATE, git-ignored. Do not commit. */\n"
        "#ifndef BM_SECRETS_H\n#define BM_SECRETS_H\n"
        f"#define BM_DEVICE_ID      \"{a.device_id}\"\n"
        f"#define BM_DEVICE_TOKEN   \"{dev_tok}\"\n"
        f"#define BM_WIFI_SSID      \"{c_escape(ssid)}\"\n"
        f"#define BM_WIFI_PASS      \"{c_escape(pw)}\"\n"
        f"#define BM_SERVER_IP      \"{a.server_ip}\"\n"
        f"#define BM_SERVER_PORT    {a.port}\n"
        "#define BM_CA_PEM \\\n" + c_string(ca_pem).replace("\n", " \\\n") + "\n#endif\n",
        encoding="utf-8")

    raw = root / "android" / "app" / "src" / "main" / "res" / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    (raw / "bm_ca.pem").write_text(ca_pem, encoding="ascii")
    print(f"credentials written to {out} (private). App token is in tokens.txt; enter it in the app settings.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
