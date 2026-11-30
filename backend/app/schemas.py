"""Request/response schemas with explicit bounds (all device input is untrusted)."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

EventType = Literal[
    "boot", "cry", "temp_high", "temp_low", "rh_high", "rh_low", "light_change",
    "obstruction", "device_moved", "sensor_fault", "audio_fault", "wifi_restored",
    "queue_overflow", "local_ack", "test_alarm",
]
EventState = Literal["start", "end", "point"]
Quality = Literal["ok", "stale", "fault", "unknown"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ReadingIn(Strict):
    seq: int = Field(ge=0, le=2**32 - 1)
    uptime_ms: int = Field(ge=0, le=2**40)
    temp_c: Optional[float] = Field(default=None, ge=-40, le=125)
    rh_pct: Optional[float] = Field(default=None, ge=0, le=100)
    lux: Optional[float] = Field(default=None, ge=0, le=200000)
    prox: Optional[int] = Field(default=None, ge=0, le=1023)
    tilt_deg: Optional[float] = Field(default=None, ge=0, le=180)
    q_temp: Quality = "unknown"
    q_rh: Quality = "unknown"
    q_light: Quality = "unknown"
    q_prox: Quality = "unknown"
    q_imu: Quality = "unknown"


class EventIn(Strict):
    seq: int = Field(ge=0, le=2**32 - 1)
    uptime_ms: int = Field(ge=0, le=2**40)
    type: EventType
    state: EventState = "point"
    value: Optional[float] = Field(default=None, ge=-1e6, le=1e6)
    confidence: Optional[float] = Field(default=None, ge=0, le=1)
    ref_seq: Optional[int] = Field(default=None, ge=0, le=2**32 - 1)   # local_ack -> acknowledged event
    detail: str = Field(default="", max_length=96)


class DeviceConfigIn(Strict):
    temp_high_c: float
    temp_low_c: float
    rh_high_pct: float
    rh_low_pct: float
    hysteresis_temp_c: float
    hysteresis_rh_pct: float
    cry_threshold: float = Field(ge=0, le=1)
    cry_confirm_windows: int = Field(ge=1, le=20)
    cry_suppress_s: int = Field(ge=0, le=3600)
    report_period_s: int = Field(ge=1, le=600)


class StatusIn(Strict):
    state: Literal["normal", "alert", "fault"]
    fw: str = Field(max_length=24)
    wifi_rssi: Optional[int] = Field(default=None, ge=-127, le=0)
    heap_free: Optional[int] = Field(default=None, ge=0)
    heap_min: Optional[int] = Field(default=None, ge=0)
    audio_overruns: Optional[int] = Field(default=None, ge=0)
    queue_drops: Optional[int] = Field(default=None, ge=0)
    events_pending: Optional[int] = Field(default=None, ge=0)
    faults: list[str] = Field(default_factory=list, max_length=16)
    cfg: Optional[DeviceConfigIn] = None


class TelemetryIn(Strict):
    v: Literal[1]
    device_id: str = Field(min_length=1, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")
    boot_id: int = Field(ge=0, le=2**32 - 1)
    uptime_ms: int = Field(ge=0, le=2**40)       # device uptime when this request was built
    status: StatusIn
    readings: list[ReadingIn] = Field(default_factory=list, max_length=64)
    events: list[EventIn] = Field(default_factory=list, max_length=64)
    acks_applied: list[int] = Field(default_factory=list, max_length=16)   # alert ids silenced on device


class AckOut(BaseModel):
    alert_id: int
    event_seq: int
    boot_id: int


class TelemetryOut(BaseModel):
    server_time_ms: int
    stored_through: Optional[int]
    duplicates: int
    pending_acks: list[AckOut]


class DeliveryIn(Strict):
    alert_id: int = Field(ge=1)
    client_id: str = Field(min_length=1, max_length=40, pattern=r"^[A-Za-z0-9_.-]+$")
    notified_at_client_ms: int = Field(ge=0)
    client_offset_ms: Optional[int] = None      # client clock minus server clock estimate
