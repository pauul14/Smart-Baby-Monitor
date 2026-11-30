"""E1 + formal E2: on-device evaluation of the FROZEN cry pipeline with unseen licensed clips, and
crying-to-Android-notification trials in the same pass (approved hardware session only).

Preconditions (all checked; any failure = refusal, nothing is played):
  - `ml/freeze.py --verify` passes; the board's periodic #ID line names the frozen model id and
    threshold (no #ID line = STOP, a missing banner never lets unknown firmware pass);
  - manifest rows are split=test only, and none of their groups appears in train/val (splits.json);
  - >= 20 cry and >= 20 non-cry clips incl. speech, music and household/environment families.
Each trial (explicit id): play the clip once (laptop speaker) and record
  t_play  = host UTC just before playback starts (same clock as the backend),
  device  = cry `#EVT ... type=cry,state=start` lines and `#WIN` probabilities during the clip (+2 s),
  backend = cry alert created for this trial (alerts table, read-only), and
  phone   = delivery receipt (deliveries table: phone time - phone/server offset).
Outcomes are recorded separately: detection (device cry start: yes/no; and the firmware 2-of-3 rule
applied to the device's own #WIN outputs), backend alert (yes/no), phone receipt (yes/no within 60 s).
Timing, two DISTINCT measured intervals per delivered trial (laptop = playback host = backend clock):
  playback_to_notification_ms : host "playback started" -> phone notification (phone time converted
                                with the app's measured offset). Includes the OS audio-output delay.
  event_to_notification_ms    : device cry-start event (captured_at, i.e. after acquisition, windows and
                                2-of-3 confirmation) -> phone notification.
The true capture-to-notification interval (sound reaching the microphone -> notification) is NOT
directly measured: it equals playback_to_notification minus the OS audio-output delay, which is
UNMEASURED (no bound is claimed). Phone offset error is bounded by half the app's API round trip.
Device cry suppression is 60 s and the backend merges cry alerts within 60 s, so the runner waits 65 s
after any device cry start before the next trial. All trials are preserved; invalid ones with reasons.
No tuning happens here. Outputs evidence/hardware/eval_<session>/ (trials.csv, report.json, COMPLETE/INCOMPLETE).

Usage: python tools/hw/evaluate_acoustic.py --session E1 --log <session serial.log> [--db backend/data/monitor.sqlite3]
"""
from __future__ import annotations

import argparse
import csv
import json
import pathlib
import re
import sqlite3
import subprocess
import sys
import time
from collections import Counter

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from session_common import ROOT, LogTail, Session, read_manifest, require_identity  # noqa: E402

WIN = re.compile(r"#WIN,t=(\d+),prob=([\d.]+),level=(-?[\d.]+),valid=(\d)")
FAMILIES_REQUIRED = ("speech", "music", "household_env")
SPACING_S = 65.0
RECEIPT_WAIT_S = 60.0


def confirm(probs, thr, k=2, n=3):
    hist = []
    for p in probs:
        hist = (hist + [p >= thr])[-n:]
        if sum(hist) >= k:
            return True
    return False


def check_independence(rows: list[dict], splits: dict) -> None:
    """Every evaluation clip must be split=test and its group must not occur in train/val."""
    group_splits: dict[str, set] = {}
    for c in splits.values():
        group_splits.setdefault(c["group"], set()).add(c["split"])
    bad = []
    for r in rows:
        s = splits.get(r["clip_id"])
        if s is None or s["split"] != "test":
            bad.append((r["clip_id"], "not a test-split clip"))
        elif group_splits.get(s["group"], set()) - {"test"}:
            bad.append((r["clip_id"], f"group {s['group']} also in {group_splits[s['group']] - {'test'}}"))
    if bad:
        raise SystemExit(f"refusing: manifest not independent of training/validation: {bad[:5]}")


def check_minimums(rows: list[dict]) -> None:
    fam = Counter(r["family"] for r in rows)
    n_cry = sum(r["label"] == "cry" for r in rows)
    if n_cry < 20 or len(rows) - n_cry < 20 or not all(fam.get(f, 0) for f in FAMILIES_REQUIRED):
        raise SystemExit(f"refusing: manifest below the minimum set (cry {n_cry}, families {dict(fam)})")


class Backend:
    """Read-only view of the backend database for alert/receipt correlation."""

    def __init__(self, db: pathlib.Path):
        self.db = db

    def cry_alert_after(self, t_ms: int, until_ms: int):
        uri = f"file:{self.db.as_posix()}?mode=ro"
        with sqlite3.connect(uri, uri=True) as c:
            c.row_factory = sqlite3.Row
            a = c.execute("SELECT a.id, a.created_at_ms, e.captured_at_ms FROM alerts a JOIN events e ON e.id=a.event_id "
                          "WHERE a.kind='cry' AND e.captured_at_ms>=? AND e.captured_at_ms<=? ORDER BY a.id LIMIT 1",
                          (t_ms, until_ms)).fetchone()
            if a is None:
                return None, None
            d = c.execute("SELECT notified_at_client_ms, client_offset_ms FROM deliveries WHERE alert_id=? "
                          "ORDER BY id LIMIT 1", (a["id"],)).fetchone()
            return dict(a), (dict(d) if d else None)


def run_trial(tid, r, log, play, backend, thr, now=time.time, sleep=time.sleep, k=2, n=3) -> dict:
    t_play = now()
    dur = play(r) if r["family"] != "silence" else (sleep(8.0) or 8.0)
    sleep(2.0)
    wins = [WIN.search(l) for l in log.since(t_play + 0.3, "#WIN")]
    probs = [float(m.group(2)) for m in wins if m and m.group(4) == "1"]
    invalid = sum(1 for m in wins if m and m.group(4) != "1")
    evts = [l for l in log.since(t_play, "#EVT") if "type=cry" in l and "state=start" in l]
    t = {"trial": tid, "clip_id": r["clip_id"], "label": r["label"], "category": r.get("category", ""),
         "family": r["family"], "reuse": r.get("reuse", ""), "t_play_ms": int(t_play * 1000), "seconds": round(dur, 2), "windows": len(probs),
         "invalid_windows": invalid, "max_prob": max(probs) if probs else None,
         "detected_rule": int(confirm(probs, thr, k, n)), "device_event": int(bool(evts)),
         "alert_id": None, "alert_latency_ms": None, "playback_to_notification_ms": None,
         "event_to_notification_ms": None, "outcome": "", "reason": ""}
    if len(probs) < 3:
        t["outcome"], t["reason"] = "invalid", "fewer than 3 valid audio windows"
        return t
    if not evts:
        t["outcome"] = "no_detection" if r["label"] == "cry" else "correct_reject"
        return t
    # device decided "cry": follow it through backend and phone
    deadline = now() + RECEIPT_WAIT_S
    alert = rec = None
    while now() < deadline:
        alert, rec = backend.cry_alert_after(int(t_play * 1000), int((t_play + dur + 10) * 1000))
        if rec:
            break
        sleep(1.0)
    if alert:
        t["alert_id"] = alert["id"]
        t["alert_latency_ms"] = alert["created_at_ms"] - t["t_play_ms"]
    if rec:
        notified_server = rec["notified_at_client_ms"] - (rec["client_offset_ms"] or 0)
        t["playback_to_notification_ms"] = notified_server - t["t_play_ms"]
        if alert:
            t["event_to_notification_ms"] = notified_server - alert["captured_at_ms"]
    base = "detected" if r["label"] == "cry" else "false_positive"
    t["outcome"] = base + ("_delivered" if rec else "_alert_no_receipt" if alert else "_no_backend_alert")
    return t


def summarize(trials: list[dict], thr: float) -> dict:
    valid = [t for t in trials if t["outcome"] != "invalid"]
    cry = [t for t in valid if t["label"] == "cry"]
    non = [t for t in valid if t["label"] != "cry"]
    tp = sum(t["device_event"] for t in cry)
    fn = len(cry) - tp
    fp = sum(t["device_event"] for t in non)
    tn = len(non) - fp
    pr = tp / (tp + fp) if tp + fp else 0.0
    rc = tp / (tp + fn) if tp + fn else 0.0
    def stats(key):
        v = sorted(t[key] for t in cry if t[key] is not None)
        return {"n": len(v), "min": v[0], "median": v[len(v) // 2], "max": v[-1]} if v else None
    return {
        "threshold": thr, "decision": "device cry start event (firmware k-of-n confirmation + suppression; see confirm_rule)",
        "confusion": {"tp": tp, "fn": fn, "fp": fp, "tn": tn},
        "precision": pr, "recall": rc, "f1": 2 * pr * rc / (pr + rc) if pr + rc else 0.0,
        "rule_on_device_windows_agreement": sum(t["detected_rule"] == t["device_event"] for t in valid),
        "false_positives_by_category": dict(Counter(t["category"] for t in non if t["device_event"])),
        "noncry_by_reuse": {k: {"trials": sum(1 for t in non if (t.get("reuse") or "fresh") == k),
                                "false_positives": sum(t["device_event"] for t in non if (t.get("reuse") or "fresh") == k)}
                            for k in sorted({t.get("reuse") or "fresh" for t in non})},
        "failure_examples": [t for t in valid if bool(t["device_event"]) != (t["label"] == "cry")][:20],
        "invalid_trials": [t for t in trials if t["outcome"] == "invalid"],
        "notification": {
            "cry_trials": len(cry), "detected": tp, "detection_failures": fn,
            "delivered": sum(t["outcome"] == "detected_delivered" for t in cry),
            "delivery_failures": sum(t["outcome"] in ("detected_alert_no_receipt", "detected_no_backend_alert") for t in cry),
            "playback_to_notification_ms": stats("playback_to_notification_ms"),
            "event_to_notification_ms": stats("event_to_notification_ms"),
            "capture_to_notification": "not directly measured: playback_to_notification minus the UNMEASURED "
                                       "OS audio-output delay (no bound claimed)",
            "phone_offset_error": "<= half the app's measured API round trip"},
        "counts": {"accepted_cry": len(cry), "accepted_noncry": len(non), "invalid": len(trials) - len(valid)},
    }


PROVISIONAL = ("PROVISIONAL engineering evidence: audio captured by the board's ONBOARD microphone M1 (ES8388 LINPUT1). "
               "The assignment requires an external microphone; instructor acceptance of M1 is pending. These results "
               "do not satisfy the external-microphone requirement.")


def setup_checks(ses, a, read):
    """S1-S3 before any playback (tools/hw/mic_response.py: device, volume, MEASURED distance incl. 'measured'),
    then S4: confirmed endpoint unmuted and unchanged. Returns (setup, reason or None)."""
    import types
    import mic_response as mr
    ns = types.SimpleNamespace(expect_device=a.expect_device, expect_volume=a.expect_volume,
                               expect_distance_cm=a.expect_distance_cm, tone_amp=None)
    setup, reason = mr.confirm_setup(ses, ns, read=read)
    if reason:
        return setup, reason
    ep = read()
    if ep and ep.get("muted"):
        ses.cue("The laptop output is MUTED: unmute it (do not change the volume), then press Enter.", ask=True)
        ep = read()
    r = mr.check_unchanged(setup["confirmed_endpoint"], ep)
    setup["S4_unchanged_unmuted_at_start"] = r is None
    return setup, (f"S4: {r}" if r else None)


def main(argv=None, play=None, now=time.time, sleep=time.sleep, read=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--session", required=True)
    ap.add_argument("--log", required=True, help="serial.log written by serial_capture.py for this session")
    ap.add_argument("--manifest", default="ml/manifest/playback_test.csv")
    ap.add_argument("--db", default=str(ROOT / "backend" / "data" / "monitor.sqlite3"))
    ap.add_argument("--silence", type=int, default=5)
    ap.add_argument("--expect-device", default="Speakers (Realtek(R) Audio)")
    ap.add_argument("--expect-volume", type=float, required=True)
    ap.add_argument("--expect-distance-cm", type=float, required=True)
    ap.add_argument("--expect-build", default=None)
    ap.add_argument("--frozen", default="ml/models/frozen.json", help="freeze record of the pipeline on the board")
    ap.add_argument("--freeze-script", default="ml/freeze.py")
    ap.add_argument("--bounded-check", action="store_true",
                    help="second-distance robustness check on a subset: minimums not required; NOT E1/E2 evidence")
    a = ap.parse_args(argv)
    if read is None:
        import mic_response
        read = mic_response.read_endpoint
    if subprocess.run([sys.executable, str(ROOT / a.freeze_script), "--verify"]).returncode:
        print("refusing: pipeline not frozen or changed since freeze")
        return 2
    frozen = json.loads((ROOT / a.frozen).read_text())
    rule_k, rule_n = int(frozen.get("confirm_k", 2)), int(frozen.get("confirm_n", 3))
    rows = read_manifest(ROOT / a.manifest, {"test"})
    splits = {c["clip_id"]: c for c in json.loads((ROOT / "ml" / "manifest" / "splits.json").read_text())["clips"]}
    check_independence(rows, splits)
    if not a.bounded_check:
        check_minimums(rows)
    log = LogTail(pathlib.Path(a.log))
    want = {"model": frozen["model_id"], "thr": round(frozen["threshold"], 2), "net": 1, "buz": "muted"}
    if a.expect_build:
        want["build"] = a.expect_build
    ident = require_identity(log, now() - 30, want, now=now, sleep=sleep)
    if play is None:
        from capture_training import play as play_file
        play = lambda r: play_file(ROOT / "ml" / "data" / "raw" / r["path"])  # noqa: E731
    ses = Session(a.session, "eval")
    (ses.dir / "identity.json").write_text(json.dumps(ident, indent=2) + "\n")
    print(PROVISIONAL)
    setup, reason = setup_checks(ses, a, read)
    (ses.dir / "setup.json").write_text(json.dumps(setup, indent=2) + "\n")
    if reason:
        print(f"STOP before playback: {reason}. No clip was played.")
        ses.finish(required=0, ok=False, extra={"aborted": reason, "provisional": PROVISIONAL})
        return 2
    import mic_response as mr
    backend = Backend(pathlib.Path(a.db))
    items = rows + [{"clip_id": f"silence:{a.session}:{i}", "label": "noncry", "category": "silence",
                     "family": "silence"} for i in range(a.silence)]
    trials, last_cry, stopped = [], -1e9, None
    for tid, r in enumerate(items, 1):
        wait = SPACING_S - (now() - last_cry)
        if wait > 0:
            sleep(wait)
        changed = mr.check_unchanged(setup["confirmed_endpoint"], read())      # S4 before every clip
        if changed:
            stopped = f"S4 before trial {tid}: {changed}"
            print(f"STOP: {stopped}. Remaining clips not played; trials so far are kept.")
            break
        t = run_trial(tid, r, log, play, backend, frozen["threshold"], now=now, sleep=sleep, k=rule_k, n=rule_n)
        if t["device_event"]:
            last_cry = now()
        (ses.accept if t["outcome"] != "invalid" else lambda x: ses.reject(x, x["reason"]))(t)
        trials.append(t)
        print(f"[{tid}/{len(items)}] {r['clip_id']} {t['outcome']} max_p={t['max_prob']}")
    if not trials:
        ses.finish(required=0, ok=False, extra={"aborted": stopped, "provisional": PROVISIONAL})
        return 1
    with open(ses.dir / "trials.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(trials[0]))
        w.writeheader()
        w.writerows(trials)
    rep = summarize(trials, frozen["threshold"])
    rep["model_id"] = frozen["model_id"]
    rep["confirm_rule"] = {"k": rule_k, "n": rule_n}
    rep["bounded_check"] = bool(a.bounded_check)
    rep["provisional"] = PROVISIONAL
    rep["setup"] = {k: setup.get(k) for k in ("expect", "confirmed_endpoint", "distance_cm", "S1_output_device",
                                              "S2_volume", "S3_distance", "S4_unchanged_unmuted_at_start")}
    rep["stopped"] = stopped
    (ses.dir / "report.json").write_text(json.dumps(rep, indent=2) + "\n", encoding="utf-8")
    c = rep["counts"]
    ok = (stopped is None and c["accepted_cry"] >= 20 and c["accepted_noncry"] >= 20
          and rep["notification"]["cry_trials"] >= 10)
    if a.bounded_check:                  # complete = every listed clip was played; not a minimum-count evaluation
        ok = stopped is None and c["invalid"] == 0
    ses.finish(required=0, extra={"minimums_met": ok, "stopped": stopped, "provisional": PROVISIONAL, **c}, ok=ok)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
