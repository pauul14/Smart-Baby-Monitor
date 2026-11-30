"""Backend configuration.

Secrets (token hashes, TLS key paths) live in an ignored local TOML file created by
tools/provision.py. `config.example.toml` documents every field with safe values.
"""
from __future__ import annotations

import dataclasses
import os
import pathlib
import tomllib

BACKEND_DIR = pathlib.Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = BACKEND_DIR / "config.local.toml"


@dataclasses.dataclass(frozen=True)
class AlertPolicy:
    cry_suppress_s: int = 60          # merge repeated cry alerts within this window
    env_suppress_s: int = 300         # ignore a repeated start of the same env alarm
    offline_after_s: int = 30         # no telemetry for this long -> "device offline" fault
    stale_after_s: int = 20           # readings older than this are shown as stale


@dataclasses.dataclass(frozen=True)
class Settings:
    db_path: pathlib.Path
    device_token_sha256: dict[str, str]     # device_id -> sha256(token) hex
    app_token_sha256: list[str]
    policy: AlertPolicy
    max_body_bytes: int = 32768
    tls_cert: pathlib.Path | None = None
    tls_key: pathlib.Path | None = None
    host: str = "0.0.0.0"
    port: int = 8443


def load(path: str | os.PathLike | None = None) -> Settings:
    p = pathlib.Path(path or os.environ.get("BM_CONFIG", DEFAULT_CONFIG))
    with open(p, "rb") as f:
        raw = tomllib.load(f)
    base = p.parent
    srv = raw.get("server", {})
    auth = raw["auth"]
    pol = AlertPolicy(**raw.get("alerts", {}))

    def rel(v):
        return (base / v).resolve() if v else None

    return Settings(
        db_path=rel(raw.get("database", {}).get("path", "data/monitor.sqlite3")),
        device_token_sha256={k: v.lower() for k, v in auth["devices"].items()},
        app_token_sha256=[h.lower() for h in auth["app_tokens_sha256"]],
        policy=pol,
        max_body_bytes=int(srv.get("max_body_bytes", 32768)),
        tls_cert=rel(srv.get("tls_cert")),
        tls_key=rel(srv.get("tls_key")),
        host=srv.get("host", "0.0.0.0"),
        port=int(srv.get("port", 8443)),
    )
