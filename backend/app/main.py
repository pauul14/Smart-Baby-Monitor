"""Smart Baby Monitor backend (FastAPI + SQLite).

Device API  : POST /api/v1/device/telemetry        (Bearer device token)
App API     : GET  /api/v1/status | readings | events | alerts | settings
              POST /api/v1/alerts/{id}/ack | /api/v1/deliveries   (Bearer app token)
Health      : GET  /api/v1/health (no auth, no data)

Timestamps: the server clock (UTC ms) is authoritative. A record's capture time is
reconstructed as  received_at - (request.uptime_ms - record.uptime_ms)  — both
uptimes come from the same device boot, so only the request's transit delay
(bounded by its round-trip time) is uncertain. See docs/timing_and_clocks.md.
"""
from __future__ import annotations

import hashlib
import hmac
import threading
import time
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse

from . import alerts as rules
from .config import Settings
from .db import Store, dumps
from .schemas import DeliveryIn, TelemetryIn, TelemetryOut


def now_ms() -> int:
    return time.time_ns() // 1_000_000


def _sha(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_app(settings: Settings, clock=now_ms, start_monitor: bool = True) -> FastAPI:
    store = Store(settings.db_path)
    pol = settings.policy
    stop = threading.Event()

    def offline_sweep():
        t = clock()
        for d in store.q("SELECT device_id, last_seen_ms, online FROM devices"):
            if rules.offline_decision(d["last_seen_ms"], bool(d["online"]), t, pol) == "go_offline":
                with store.tx() as c:
                    c.execute("UPDATE devices SET online=0 WHERE device_id=?", (d["device_id"],))
                    age = (t - d["last_seen_ms"]) // 1000
                    c.execute("INSERT INTO alerts(device_id,kind,priority,title,body,created_at_ms,updated_at_ms)"
                              " VALUES(?,?,?,?,?,?,?)",
                              (d["device_id"], "offline", "high", "Monitor offline",
                               f"No data from the monitor for {age} s (Wi-Fi, power or server path).", t, t))

    def monitor_loop():
        while not stop.wait(2.0):
            try:
                offline_sweep()
            except Exception:  # keep the sweeper alive; errors surface in logs
                import traceback
                traceback.print_exc()

    @asynccontextmanager
    async def lifespan(app):
        th = None
        if start_monitor:
            th = threading.Thread(target=monitor_loop, name="offline-sweep", daemon=True)
            th.start()
        yield
        stop.set()

    app = FastAPI(title="Smart Baby Monitor (BCA182 classroom prototype)", version="0.1.0", lifespan=lifespan)
    app.state.store = store
    app.state.offline_sweep = offline_sweep

    # ---- body size limit -------------------------------------------------
    @app.middleware("http")
    async def limit_body(request: Request, call_next):
        cl = request.headers.get("content-length")
        if cl is not None and (not cl.isdigit() or int(cl) > settings.max_body_bytes):
            return JSONResponse({"detail": "body too large"}, status_code=413)
        return await call_next(request)

    # ---- auth --------------------------------------------------------------
    def bearer(request: Request) -> str:
        h = request.headers.get("authorization", "")
        if not h.lower().startswith("bearer ") or len(h) > 200:
            raise HTTPException(401, "missing bearer token")
        return h[7:].strip()

    def device_auth(body_device: str, token: str):
        expected = settings.device_token_sha256.get(body_device)
        if expected is None or not hmac.compare_digest(_sha(token), expected):
            raise HTTPException(401, "invalid device credentials")

    def app_auth(request: Request):
        digest = _sha(bearer(request))
        if not any(hmac.compare_digest(digest, h) for h in settings.app_token_sha256):
            raise HTTPException(401, "invalid app token")

    # ---- device ingestion --------------------------------------------------
    @app.post("/api/v1/device/telemetry", response_model=TelemetryOut)
    def telemetry(msg: TelemetryIn, request: Request):
        device_auth(msg.device_id, bearer(request))
        recv = clock()
        for r in [*msg.readings, *msg.events]:
            if r.uptime_ms > msg.uptime_ms:
                raise HTTPException(422, f"record seq {r.seq} is newer than the request")
        dup = 0
        with store.tx() as c:
            prev = c.execute("SELECT online FROM devices WHERE device_id=?", (msg.device_id,)).fetchone()
            was_offline = prev is not None and prev["online"] == 0
            cfg = dumps(msg.status.cfg.model_dump()) if msg.status.cfg else None
            c.execute(
                "INSERT INTO devices(device_id,last_seen_ms,last_boot_id,last_uptime_ms,last_status_json,last_cfg_json,online)"
                " VALUES(?,?,?,?,?,?,1) ON CONFLICT(device_id) DO UPDATE SET last_seen_ms=excluded.last_seen_ms,"
                " last_boot_id=excluded.last_boot_id, last_uptime_ms=excluded.last_uptime_ms,"
                " last_status_json=excluded.last_status_json,"
                " last_cfg_json=COALESCE(excluded.last_cfg_json, devices.last_cfg_json), online=1",
                (msg.device_id, recv, msg.boot_id, msg.uptime_ms, dumps(msg.status.model_dump(exclude={"cfg"})), cfg))
            c.execute("INSERT INTO status_log(device_id,received_at_ms,boot_id,uptime_ms,state,json) VALUES(?,?,?,?,?,?)",
                      (msg.device_id, recv, msg.boot_id, msg.uptime_ms, msg.status.state,
                       dumps(msg.status.model_dump(exclude={"cfg"}))))
            if was_offline:
                c.execute("UPDATE alerts SET status='resolved', resolved_at_ms=?, updated_at_ms=? "
                          "WHERE device_id=? AND kind='offline' AND status!='resolved'", (recv, recv, msg.device_id))

            def captured(up):
                return recv - (msg.uptime_ms - up)

            for r in msg.readings:
                cur = c.execute(
                    "INSERT OR IGNORE INTO readings(device_id,boot_id,seq,captured_at_ms,received_at_ms,uptime_ms,"
                    "temp_c,rh_pct,lux,prox,tilt_deg,q_temp,q_rh,q_light,q_prox,q_imu)"
                    " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (msg.device_id, msg.boot_id, r.seq, captured(r.uptime_ms), recv, r.uptime_ms, r.temp_c, r.rh_pct,
                     r.lux, r.prox, r.tilt_deg, r.q_temp, r.q_rh, r.q_light, r.q_prox, r.q_imu))
                dup += cur.rowcount == 0
            for e in msg.events:
                cur = c.execute(
                    "INSERT OR IGNORE INTO events(device_id,boot_id,seq,captured_at_ms,received_at_ms,uptime_ms,"
                    "type,state,value,confidence,ref_seq,detail) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                    (msg.device_id, msg.boot_id, e.seq, captured(e.uptime_ms), recv, e.uptime_ms, e.type, e.state,
                     e.value, e.confidence, e.ref_seq, e.detail))
                if cur.rowcount == 0:
                    dup += 1
                    continue            # duplicates never re-trigger alerts
                ev = {"id": cur.lastrowid, **e.model_dump()}
                _apply_event_rules(c, msg.device_id, msg.boot_id, ev, recv)
            for alert_id in msg.acks_applied:
                c.execute("UPDATE acks SET delivered_to_device_ms=? WHERE alert_id=? AND delivered_to_device_ms IS NULL",
                          (recv, alert_id))
            pend = c.execute(
                "SELECT a.alert_id, e.seq AS event_seq, e.boot_id FROM acks a JOIN alerts al ON al.id=a.alert_id"
                " JOIN events e ON e.id=al.event_id WHERE al.device_id=? AND e.boot_id=?"
                " AND a.delivered_to_device_ms IS NULL AND a.actor='app' ORDER BY a.id LIMIT 16",
                (msg.device_id, msg.boot_id)).fetchall()
        seqs = [r.seq for r in msg.readings] + [e.seq for e in msg.events]
        return TelemetryOut(server_time_ms=clock(), stored_through=max(seqs) if seqs else None,
                            duplicates=dup, pending_acks=[dict(p) for p in pend])

    def _apply_event_rules(c, device_id, boot_id, ev, recv):
        if ev["type"] == "local_ack":
            if ev.get("ref_seq") is None:
                return
            row = c.execute("SELECT al.id FROM alerts al JOIN events e ON e.id=al.event_id WHERE e.device_id=?"
                            " AND e.boot_id=? AND e.seq=? AND al.status='open'",
                            (device_id, boot_id, ev["ref_seq"])).fetchone()
            if row:
                c.execute("UPDATE alerts SET status='acknowledged', acked_at_ms=?, acked_by='device_button',"
                          " updated_at_ms=? WHERE id=?", (recv, recv, row["id"]))
                c.execute("INSERT INTO acks(alert_id,actor,at_ms,delivered_to_device_ms) VALUES(?,?,?,?)",
                          (row["id"], "device_button", recv, recv))
            return
        kind = rules.KIND_BY_EVENT.get(ev["type"], (None,))[0]
        recent = None
        if kind:
            r = c.execute("SELECT * FROM alerts WHERE device_id=? AND kind=? AND status!='resolved'"
                          " ORDER BY id DESC LIMIT 1", (device_id, kind)).fetchone()
            recent = dict(r) if r else None
        d = rules.decide(ev, recent, pol, recv)
        if d.action == "create":
            c.execute("INSERT INTO alerts(device_id,kind,priority,title,body,event_id,created_at_ms,updated_at_ms)"
                      " VALUES(?,?,?,?,?,?,?,?)",
                      (device_id, d.kind, d.priority, d.title, rules.describe(ev), ev["id"], recv, recv))
        elif d.action == "merge":
            c.execute("UPDATE alerts SET occurrences=occurrences+1, updated_at_ms=? WHERE id=?", (recv, d.target_alert_id))
        elif d.action == "resolve":
            c.execute("UPDATE alerts SET status='resolved', resolved_at_ms=?, updated_at_ms=? WHERE id=?",
                      (recv, recv, d.target_alert_id))

    # ---- app API -------------------------------------------------------------
    @app.get("/api/v1/health")
    def health():
        return {"ok": True, "server_time_ms": clock()}

    @app.get("/api/v1/status", dependencies=[Depends(app_auth)])
    def status():
        t = clock()
        devs = []
        for d in store.q("SELECT * FROM devices ORDER BY device_id"):
            age_ms = t - d["last_seen_ms"] if d["last_seen_ms"] else None
            latest = store.one("SELECT * FROM readings WHERE device_id=? ORDER BY captured_at_ms DESC, id DESC LIMIT 1",
                               (d["device_id"],))
            cry = store.one("SELECT * FROM alerts WHERE device_id=? AND kind='cry' ORDER BY id DESC LIMIT 1",
                            (d["device_id"],))
            import json as _j
            st = _j.loads(d["last_status_json"]) if d["last_status_json"] else {}
            stale = age_ms is None or age_ms > pol.stale_after_s * 1000
            fault_events = store.q("SELECT type, state, detail FROM events WHERE device_id=? AND boot_id=? "
                                   "AND type IN ('sensor_fault','audio_fault') ORDER BY seq",
                                   (d["device_id"], d["last_boot_id"])) if d["last_boot_id"] is not None else []
            faults = sorted(set(st.get("faults", [])) | set(rules.active_faults(fault_events)))     # F7
            devs.append({
                "device_id": d["device_id"], "online": bool(d["online"]), "last_update_ms": d["last_seen_ms"],
                "age_s": None if age_ms is None else round(age_ms / 1000, 1), "stale": stale,
                "stale_after_s": pol.stale_after_s, "state": st.get("state"), "faults": faults,
                "wifi_rssi": st.get("wifi_rssi"), "fw": st.get("fw"), "boot_id": d["last_boot_id"],
                "latest_reading": latest,
                "cry": {"active": bool(cry and cry["status"] == "open"), "last_alert": cry},
            })
        open_alerts = store.q("SELECT * FROM alerts WHERE status='open' ORDER BY id DESC LIMIT 20")
        return {"server_time_ms": t, "devices": devs, "open_alerts": open_alerts,
                "disclaimer": "Classroom prototype; not a medical or safety device."}

    @app.get("/api/v1/readings", dependencies=[Depends(app_auth)])
    def readings(since_ms: int = Query(0, ge=0), limit: int = Query(200, ge=1, le=2000)):
        return {"server_time_ms": clock(), "items": store.q(
            "SELECT * FROM readings WHERE captured_at_ms>=? ORDER BY captured_at_ms DESC, id DESC LIMIT ?",
            (since_ms, limit))}

    @app.get("/api/v1/events", dependencies=[Depends(app_auth)])
    def events(since_ms: int = Query(0, ge=0), limit: int = Query(200, ge=1, le=2000),
               type: str | None = Query(None, max_length=24, pattern=r"^[a-z_]+$")):
        sql, args = "SELECT * FROM events WHERE captured_at_ms>=?", [since_ms]
        if type:
            sql += " AND type=?"
            args.append(type)
        sql += " ORDER BY captured_at_ms DESC, id DESC LIMIT ?"
        args.append(limit)
        return {"server_time_ms": clock(), "items": store.q(sql, args)}

    @app.get("/api/v1/alerts", dependencies=[Depends(app_auth)])
    def list_alerts(after_id: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=500),
                    status: str | None = Query(None, pattern=r"^(open|acknowledged|resolved)$")):
        sql, args = "SELECT * FROM alerts WHERE id>?", [after_id]
        if status:
            sql += " AND status=?"
            args.append(status)
        sql += " ORDER BY id ASC LIMIT ?"
        args.append(limit)
        return {"server_time_ms": clock(), "items": store.q(sql, args)}

    @app.post("/api/v1/alerts/{alert_id}/ack", dependencies=[Depends(app_auth)])
    def ack(alert_id: int):
        t = clock()
        with store.tx() as c:
            row = c.execute("SELECT * FROM alerts WHERE id=?", (alert_id,)).fetchone()
            if row is None:
                raise HTTPException(404, "no such alert")
            if row["status"] == "open":
                c.execute("UPDATE alerts SET status='acknowledged', acked_at_ms=?, acked_by='app', updated_at_ms=?"
                          " WHERE id=?", (t, t, alert_id))
                c.execute("INSERT INTO acks(alert_id,actor,at_ms) VALUES(?,?,?)", (alert_id, "app", t))
            new = dict(c.execute("SELECT * FROM alerts WHERE id=?", (alert_id,)).fetchone())
        return {"server_time_ms": t, "alert": new}

    @app.post("/api/v1/deliveries", dependencies=[Depends(app_auth)])
    def delivery(d: DeliveryIn):
        t = clock()
        if store.one("SELECT id FROM alerts WHERE id=?", (d.alert_id,)) is None:
            raise HTTPException(404, "no such alert")
        with store.tx() as c:
            c.execute("INSERT OR IGNORE INTO deliveries(alert_id,client_id,notified_at_client_ms,client_offset_ms,"
                      "received_at_ms) VALUES(?,?,?,?,?)",
                      (d.alert_id, d.client_id, d.notified_at_client_ms, d.client_offset_ms, t))
        return {"server_time_ms": t}

    @app.get("/api/v1/settings", dependencies=[Depends(app_auth)])
    def get_settings():
        import json as _j
        devs = {d["device_id"]: (_j.loads(d["last_cfg_json"]) if d["last_cfg_json"] else None)
                for d in store.q("SELECT device_id, last_cfg_json FROM devices")}
        return {"server_time_ms": clock(), "device_alert_settings": devs,
                "server_policy": {"cry_suppress_s": pol.cry_suppress_s, "env_suppress_s": pol.env_suppress_s,
                                  "offline_after_s": pol.offline_after_s, "stale_after_s": pol.stale_after_s}}

    return app
