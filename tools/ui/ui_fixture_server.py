"""SYNTHETIC UI fixture server - for phone screenshots of states the real system cannot produce while the board
is OFF. Serves fixed JSON in the backend's response format; touches no database; logs nothing (no headers/tokens).
Mode is read per request from fixture_mode.txt next to this script: normal | cry | fault | offline | stale | env.
Usage: python ui_fixture_server.py <project-root>"""
import json, pathlib, ssl, sys, time, tomllib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = pathlib.Path(sys.argv[1]); HERE = pathlib.Path(__file__).parent
cfg = tomllib.loads((ROOT / "backend" / "config.local.toml").read_text(encoding="utf-8"))["server"]
cert, key = [(ROOT / "backend" / cfg[k]).resolve() for k in ("tls_cert", "tls_key")]

def now(): return int(time.time() * 1000)

def status(mode):
    t = now()
    q = "fault" if mode == "fault" else "ok"
    dev = {"device_id": "rtspark-01", "online": mode != "offline", "last_update_ms": t - (95000 if mode == "offline" else 60000 if mode == "stale" else 3000),
           "age_s": 3.0, "stale": mode in ("offline", "stale"), "stale_after_s": 20, "state": {"cry": "alert", "fault": "fault"}.get(mode, "normal"),
           "faults": ["humidity sensor"] if mode == "fault" else [], "wifi_rssi": -58, "fw": "0.2.0", "boot_id": 1,
           "latest_reading": {"captured_at_ms": t - 3000, "temp_c": 27.4, "rh_pct": 61.0, "lux": 142.0, "prox": 3, "tilt_deg": 2.0,
                              "q_temp": "ok", "q_rh": q, "q_light": "ok", "q_prox": "ok", "q_imu": "ok"},
           "cry": {"active": mode == "cry", "last_alert": None}}
    alerts = []
    if mode == "env":
        alerts = [{"id": 900003, "kind": "env", "priority": "normal", "title": "Room temperature above 27.0 °C", "body": "x",
                   "created_at_ms": t - 120000, "status": "open", "occurrences": 1, "acked_by": None}]
    if mode == "cry":
        alerts = [{"id": 900001, "kind": "cry", "priority": "high", "title": "Possible baby crying detected", "body": "x",
                   "created_at_ms": t - 40000, "status": "open", "occurrences": 2, "acked_by": None},
                  {"id": 900002, "kind": "env", "priority": "normal", "title": "Room temperature above 27.0 °C", "body": "x",
                   "created_at_ms": t - 300000, "status": "open", "occurrences": 1, "acked_by": None}]
    return {"server_time_ms": t, "devices": [dev], "open_alerts": alerts}

def events():
    t = now(); items = []
    for i, (ty, st, v, c, d) in enumerate([("cry", "start", None, 0.97, ""), ("cry", "end", None, None, ""), ("temp_high", "start", 27.6, None, ""),
                                          ("ack", "point", None, None, "phone"), ("rh_fault", "start", None, None, "no response"),
                                          ("net_offline", "start", None, None, "")]):
        items.append({"captured_at_ms": t - 60000 * (i * 7 + 1), "type": ty, "state": st, "value": v, "confidence": c, "detail": d})
    return {"items": items}

def readings():
    t = now()
    return {"items": [{"captured_at_ms": t - 30000 * i, "temp_c": 27.4 - 0.1 * i, "rh_pct": 61.0, "lux": 140.0 + i, "prox": 3, "tilt_deg": 2.0,
                       "q_temp": "ok", "q_rh": "ok" if i else "fault", "q_light": "ok", "q_prox": "ok", "q_imu": "ok"} for i in range(8)]}

SETTINGS = {"device_alert_settings": {"rtspark-01": {"temp_high_c": 30.0, "temp_low_c": 16.0, "hysteresis_temp_c": 0.5, "rh_high_pct": 70.0,
            "rh_low_pct": 30.0, "cry_threshold": 0.94, "cry_confirm_windows": 2, "cry_suppress_s": 60}},
            "server_policy": {"offline_after_s": 30, "stale_after_s": 20, "cry_suppress_s": 60}}

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass          # no logging at all (requests carry the app token)
    def _send(self, obj):
        b = json.dumps(obj).encode(); self.send_response(200)
        self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        mode = (HERE / "fixture_mode.txt").read_text().strip()
        p = self.path.split("?")[0]
        self._send(status(mode) if p == "/api/v1/status" else events() if p == "/api/v1/events" else readings() if p == "/api/v1/readings"
                   else SETTINGS if p == "/api/v1/settings" else {"items": [], "server_time_ms": now()})
    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length") or 0)); self._send({"ok": True})

ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); ctx.minimum_version = ssl.TLSVersion.TLSv1_2; ctx.load_cert_chain(cert, key)
srv = ThreadingHTTPServer(("0.0.0.0", int(cfg["port"])), H); srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
print("SYNTHETIC fixture server on", cfg["port"], flush=True); srv.serve_forever()
