"""Test fixtures. All data here is SYNTHETIC test input, not device evidence."""
import hashlib
import pathlib
import sys

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from app.config import AlertPolicy, Settings  # noqa: E402
from app.main import create_app  # noqa: E402

DEVICE_TOKEN = "test-device-token-not-secret"
APP_TOKEN = "test-app-token-not-secret"


class FakeClock:
    def __init__(self, t=1_800_000_000_000):
        self.t = t

    def __call__(self):
        return self.t

    def advance(self, ms):
        self.t += ms


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def client(tmp_path, clock):
    s = Settings(
        db_path=tmp_path / "t.sqlite3",
        device_token_sha256={"rtspark-01": hashlib.sha256(DEVICE_TOKEN.encode()).hexdigest()},
        app_token_sha256=[hashlib.sha256(APP_TOKEN.encode()).hexdigest()],
        policy=AlertPolicy(cry_suppress_s=60, env_suppress_s=300, offline_after_s=30, stale_after_s=20),
    )
    app = create_app(s, clock=clock, start_monitor=False)
    with TestClient(app) as c:
        c.app_ = app
        yield c


DEV = {"Authorization": f"Bearer {DEVICE_TOKEN}"}
APP = {"Authorization": f"Bearer {APP_TOKEN}"}


def telemetry(boot=7, uptime=10_000, readings=(), events=(), state="normal", cfg=None, acks_applied=()):
    st = {"state": state, "fw": "0.2.0", "wifi_rssi": -50, "faults": []}
    if cfg:
        st["cfg"] = cfg
    return {"v": 1, "device_id": "rtspark-01", "boot_id": boot, "uptime_ms": uptime, "status": st,
            "readings": list(readings), "events": list(events), "acks_applied": list(acks_applied)}
