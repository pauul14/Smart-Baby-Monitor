"""End-to-end HOST contract test with the firmware modules (retention queue, C JSON encoder,
TLS client, C response parser) against the real backend + app API. SYNTHETIC data; host
evidence only (the board uses lwIP instead of Windows sockets for the same calls).

Scenario: device posts a cry event -> backend alert -> app acknowledges -> next device POST
receives pending_acks (parsed by C) -> device confirms via acks_applied -> pending list empty;
a retried (duplicate) body creates no second alert; stored records leave the retention queue.
"""
import json
import subprocess

import httpx

from conftest import ROOT, build


def test_ack_roundtrip_duplicates_and_queue(server):
    exe = build("e2e_host_client", [ROOT / "tests/host/e2e_host_client.c", ROOT / "src/core/logic.c",
                                    ROOT / "src/core/json.c"])
    p = subprocess.Popen([str(exe), "127.0.0.1", str(server["port"]), str(server["ca"]), "127.0.0.1", server["token"]],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)

    def cmd(c):
        p.stdin.write(c + "\n"); p.stdin.flush()
        return json.loads(p.stdout.readline())

    app = httpx.Client(base_url=f"https://127.0.0.1:{server['port']}", verify=str(server["ca"]),
                       headers={"Authorization": "Bearer " + server["app_token"]}, timeout=10)
    r1 = cmd("cry")
    assert r1["status"] == 200 and r1["parsed"] == 1 and r1["removed"] == 2 and r1["evq"] == 0
    alerts = [a for a in app.get("/api/v1/alerts").json()["items"] if a["kind"] == "cry"]
    assert len(alerts) == 1 and alerts[0]["status"] == "open"
    r_dup = cmd("resend")                               # lost-response retry: same records again
    assert r_dup["status"] == 200
    assert len([a for a in app.get("/api/v1/alerts").json()["items"] if a["kind"] == "cry"]) == 1
    aid = alerts[0]["id"]
    assert app.post(f"/api/v1/alerts/{aid}/ack").json()["alert"]["status"] == "acknowledged"
    r2 = cmd("empty")                                   # device learns of the app ack
    assert r2["n_acks"] == 1 and r2["ack_alert"] == aid and r2["ack_seq"] == 2
    r3 = cmd("empty")                                   # device reports acks_applied
    assert r3["status"] == 200
    r4 = cmd("empty")
    assert r4["n_acks"] == 0                            # nothing pending any more
    rec = app.post("/api/v1/deliveries", json={"alert_id": aid, "client_id": "host-test", "notified_at_client_ms": 1})
    assert rec.status_code == 200
    p.stdin.write("quit" + chr(10))
    p.stdin.flush()
    p.wait(timeout=10)
    out = ROOT / "evidence" / "offline" / "e2e_host_contract.json"
    out.write_text(json.dumps({"note": "HOST evidence: firmware C modules + real backend over loopback TLS; synthetic data",
                               "steps": {"cry": r1, "resend": r_dup, "ack_seen": r2, "acks_applied": r3, "after": r4}},
                              indent=2) + "\n")
