"""API tests with SYNTHETIC telemetry (offline; not hardware evidence)."""
from conftest import APP, DEV, telemetry

CFG = {"temp_high_c": 32.0, "temp_low_c": 18.0, "rh_high_pct": 85.0, "rh_low_pct": 25.0,
       "hysteresis_temp_c": 1.0, "hysteresis_rh_pct": 3.0, "cry_threshold": 0.7,
       "cry_confirm_windows": 2, "cry_suppress_s": 60, "report_period_s": 5}


def post(client, body, headers=DEV):
    return client.post("/api/v1/device/telemetry", json=body, headers=headers)


def test_health_needs_no_auth_and_leaks_no_data(client):
    r = client.get("/api/v1/health")
    assert r.status_code == 200 and set(r.json()) == {"ok", "server_time_ms"}


def test_device_auth_required(client):
    assert post(client, telemetry(), headers={}).status_code == 401
    assert post(client, telemetry(), headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert post(client, telemetry(), headers=APP).status_code == 401   # app token is not a device token


def test_app_auth_required(client):
    assert client.get("/api/v1/status").status_code == 401
    assert client.get("/api/v1/status", headers=DEV).status_code == 401


def test_validation_rejects_bad_input(client):
    bad = telemetry(readings=[{"seq": 1, "uptime_ms": 1, "temp_c": 999}])
    assert post(client, bad).status_code == 422
    extra = telemetry()
    extra["evil"] = 1
    assert post(client, extra).status_code == 422
    future = telemetry(uptime=1000, events=[{"seq": 1, "uptime_ms": 5000, "type": "boot"}])
    assert post(client, future).status_code == 422
    big = client.post("/api/v1/device/telemetry", content=b"x" * 40000,
                      headers={**DEV, "content-type": "application/json"})
    assert big.status_code == 413


def test_retry_is_idempotent_and_capture_time_reconstructed(client, clock):
    body = telemetry(uptime=10_000, readings=[{"seq": 1, "uptime_ms": 4_000, "temp_c": 27.5, "q_temp": "ok"}],
                     events=[{"seq": 2, "uptime_ms": 9_000, "type": "cry", "state": "start", "confidence": 0.91}])
    r1 = post(client, body).json()
    assert r1["stored_through"] == 2 and r1["duplicates"] == 0
    clock.advance(3000)
    r2 = post(client, body).json()                    # same records retried
    assert r2["duplicates"] == 2
    ev = client.get("/api/v1/events", headers=APP).json()["items"]
    assert len(ev) == 1
    assert ev[0]["captured_at_ms"] == 1_800_000_000_000 - 1_000   # received_at - (10000-9000)
    rd = client.get("/api/v1/readings", headers=APP).json()["items"]
    assert len(rd) == 1 and rd[0]["captured_at_ms"] == 1_800_000_000_000 - 6_000
    alerts = client.get("/api/v1/alerts", headers=APP).json()["items"]
    assert len(alerts) == 1 and alerts[0]["kind"] == "cry"        # retry did not notify twice


def test_cry_debounce_merges_within_window(client, clock):
    post(client, telemetry(uptime=1000, events=[{"seq": 1, "uptime_ms": 900, "type": "cry", "state": "start", "confidence": 0.8}]))
    clock.advance(30_000)
    post(client, telemetry(uptime=31000, events=[{"seq": 2, "uptime_ms": 30900, "type": "cry", "state": "start", "confidence": 0.9}]))
    a = client.get("/api/v1/alerts", headers=APP).json()["items"]
    assert len(a) == 1 and a[0]["occurrences"] == 2
    clock.advance(61_000)
    post(client, telemetry(uptime=92000, events=[{"seq": 3, "uptime_ms": 91900, "type": "cry", "state": "start", "confidence": 0.9}]))
    assert len(client.get("/api/v1/alerts", headers=APP).json()["items"]) == 2


def test_env_alarm_resolves_on_end(client, clock):
    post(client, telemetry(events=[{"seq": 1, "uptime_ms": 9000, "type": "temp_high", "state": "start", "value": 33.2}]))
    clock.advance(5000)
    post(client, telemetry(uptime=15000, events=[{"seq": 2, "uptime_ms": 14000, "type": "temp_high", "state": "end", "value": 30.8}]))
    a = client.get("/api/v1/alerts", headers=APP).json()["items"]
    assert len(a) == 1 and a[0]["status"] == "resolved" and "33.2" in a[0]["body"]


def test_app_ack_delivered_to_device_until_applied(client, clock):
    post(client, telemetry(events=[{"seq": 5, "uptime_ms": 9000, "type": "cry", "state": "start", "confidence": 0.9}]))
    aid = client.get("/api/v1/alerts", headers=APP).json()["items"][0]["id"]
    r = client.post(f"/api/v1/alerts/{aid}/ack", headers=APP).json()
    assert r["alert"]["status"] == "acknowledged" and r["alert"]["acked_by"] == "app"
    p1 = post(client, telemetry(uptime=12000)).json()["pending_acks"]
    assert p1 == [{"alert_id": aid, "event_seq": 5, "boot_id": 7}]
    p2 = post(client, telemetry(uptime=13000)).json()["pending_acks"]
    assert p2 == p1                                   # repeated until the device confirms
    post(client, telemetry(uptime=14000, acks_applied=[aid]))
    assert post(client, telemetry(uptime=15000)).json()["pending_acks"] == []


def test_device_button_ack(client):
    post(client, telemetry(events=[{"seq": 1, "uptime_ms": 8000, "type": "cry", "state": "start", "confidence": 0.9},
                                   {"seq": 2, "uptime_ms": 9000, "type": "local_ack", "ref_seq": 1}]))
    a = client.get("/api/v1/alerts", headers=APP).json()["items"][0]
    assert a["status"] == "acknowledged" and a["acked_by"] == "device_button"


def test_stale_and_offline_then_recovery(client, clock):
    post(client, telemetry(cfg=CFG, readings=[{"seq": 1, "uptime_ms": 9000, "temp_c": 27.0, "q_temp": "ok"}]))
    s = client.get("/api/v1/status", headers=APP).json()["devices"][0]
    assert s["stale"] is False and s["online"] is True
    clock.advance(21_000)
    s = client.get("/api/v1/status", headers=APP).json()["devices"][0]
    assert s["stale"] is True
    clock.advance(10_000)
    client.app_.state.offline_sweep()
    client.app_.state.offline_sweep()                  # one alert per outage
    off = [a for a in client.get("/api/v1/alerts", headers=APP).json()["items"] if a["kind"] == "offline"]
    assert len(off) == 1 and off[0]["status"] == "open"
    post(client, telemetry(uptime=45000))
    off = [a for a in client.get("/api/v1/alerts", headers=APP).json()["items"] if a["kind"] == "offline"]
    assert off[0]["status"] == "resolved"
    st = client.get("/api/v1/settings", headers=APP).json()
    assert st["device_alert_settings"]["rtspark-01"]["temp_high_c"] == 32.0


def test_post_outage_backlog_keeps_capture_order(client, clock):
    # Events captured during a Wi-Fi outage arrive later in one batch.
    evs = [{"seq": i, "uptime_ms": 10_000 + i * 1000, "type": "temp_high" if i == 1 else "device_moved",
            "state": "start" if i == 1 else "point", "value": 33.0} for i in range(1, 4)]
    post(client, telemetry(uptime=60_000, events=evs))
    items = client.get("/api/v1/events", headers=APP).json()["items"]
    caps = [e["captured_at_ms"] for e in sorted(items, key=lambda e: e["seq"])]
    assert caps == sorted(caps) and caps[0] == 1_800_000_000_000 - 49_000


def test_test_alarm_always_notifies_and_delivery_receipt(client, clock):
    for i in range(3):
        post(client, telemetry(uptime=10_000 + i, events=[{"seq": i + 1, "uptime_ms": 9_000 + i, "type": "test_alarm", "value": i + 1}]))
    a = client.get("/api/v1/alerts", headers=APP).json()["items"]
    assert len(a) == 3 and all(x["kind"] == "test" for x in a)
    r = client.post("/api/v1/deliveries", headers=APP,
                    json={"alert_id": a[0]["id"], "client_id": "phone-1", "notified_at_client_ms": 1_800_000_000_500})
    assert r.status_code == 200
    assert client.post("/api/v1/deliveries", headers=APP,
                       json={"alert_id": 999, "client_id": "p", "notified_at_client_ms": 1}).status_code == 404


def test_fault_state_reporting_path_as_the_firmware_sends_it(client, clock):
    """Bounded fault-state verification (no hardware fault): the telemetry the firmware sends when its monitor task
    enters 'fault' (state="fault", faults=[] because task_net.c always sends .faults = NULL, plus a sensor_fault
    start event with detail = sensor name, task_monitor.c:75-82) -> backend status + high-priority alert; the end
    event resolves it. SYNTHETIC input - proves the reporting path only, not detection of a real sensor failure."""
    post(client, telemetry(state="fault", events=[{"seq": 1, "uptime_ms": 9000, "type": "sensor_fault",
                                                    "state": "start", "detail": "aht21"}]))
    st = client.get("/api/v1/status", headers=APP).json()["devices"][0]
    assert st["state"] == "fault" and st["faults"] == ["aht21"]   # F7: derived from the device's fault events
    a = client.get("/api/v1/alerts", headers=APP).json()["items"]
    assert len(a) == 1 and a[0]["kind"] == "sensor_fault" and a[0]["status"] == "open" and "aht21" in a[0]["body"]
    clock.advance(5000)
    post(client, telemetry(uptime=15000, state="normal", events=[{"seq": 2, "uptime_ms": 14000, "type": "sensor_fault",
                                                                  "state": "end", "detail": "aht21"}]))
    st = client.get("/api/v1/status", headers=APP).json()["devices"][0]
    assert st["state"] == "normal" and st["faults"] == []
    assert client.get("/api/v1/alerts", headers=APP).json()["items"][0]["status"] == "resolved"


# ---- F7: active faults are reported truthfully although the firmware sends faults=[] ------------------------------
def _faults(client):
    return client.get("/api/v1/status", headers=APP).json()["devices"][0]["faults"]


def test_f7_audio_fault_start_and_recovery(client, clock):
    post(client, telemetry(uptime=10_000, state="fault", events=[
        {"seq": 1, "uptime_ms": 9000, "type": "audio_fault", "state": "start", "value": 13}]))
    assert _faults(client) == ["audio"]                 # app: crying tile "Audio fault", not "Listening"
    clock.advance(5000)
    post(client, telemetry(uptime=15_000, state="normal", events=[
        {"seq": 2, "uptime_ms": 14000, "type": "audio_fault", "state": "end", "value": 0}]))
    assert _faults(client) == []


def test_f7_independent_faults_and_partial_recovery(client, clock):
    post(client, telemetry(state="fault", events=[
        {"seq": 1, "uptime_ms": 8000, "type": "sensor_fault", "state": "start", "detail": "aht21"},
        {"seq": 2, "uptime_ms": 9000, "type": "audio_fault", "state": "start"}]))
    assert _faults(client) == ["aht21", "audio"]
    clock.advance(5000)
    post(client, telemetry(uptime=15_000, state="fault", events=[
        {"seq": 3, "uptime_ms": 14000, "type": "sensor_fault", "state": "end", "detail": "aht21"}]))
    assert _faults(client) == ["audio"]


def test_f7_order_by_seq_and_new_boot_starts_clean(client, clock):
    post(client, telemetry(boot=7, state="normal", events=[     # backlog delivered out of list order
        {"seq": 4, "uptime_ms": 9500, "type": "audio_fault", "state": "end"},
        {"seq": 3, "uptime_ms": 9000, "type": "audio_fault", "state": "start"}]))
    assert _faults(client) == []
    post(client, telemetry(boot=7, uptime=12_000, state="fault", events=[
        {"seq": 5, "uptime_ms": 11000, "type": "audio_fault", "state": "start"}]))
    assert _faults(client) == ["audio"]
    clock.advance(5000)
    post(client, telemetry(boot=8, uptime=3_000, state="normal"))   # power cycle: firmware state restarts
    assert _faults(client) == []


def test_f7_normal_operation_unchanged(client):
    post(client, telemetry(events=[{"seq": 1, "uptime_ms": 9000, "type": "rh_high", "state": "start", "value": 87.1}],
                           state="alert"))
    st = client.get("/api/v1/status", headers=APP).json()["devices"][0]
    assert st["faults"] == [] and st["state"] == "alert"
