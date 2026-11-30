"""DIAGNOSIS ONLY (no fitting): compare HW-07 on-device window outputs with the same frozen pipeline on the original
files (digital path). HW-07 is a USED evaluation; nothing here selects weights, thresholds or rules.

Per trial: device windows (host time t_play+0.3 .. t_play+dur+2, exactly as tools/hw/evaluate_acoustic.py) with
prob, level (= feature[64]) and classifier-input AC RMS; digital windows of the file (C extractor, frozen model).
Writes ml/reports/diag_hw07.json.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import pathlib
import re
import sys

import numpy as np

ML = pathlib.Path(__file__).resolve().parents[1]
ROOT = ML.parent
sys.path.insert(0, str(ML))
import audio_io  # noqa: E402
import featlib  # noqa: E402

EV = ROOT / "evidence" / "hardware" / "eval_20261119T1713Ze"
LOG = ROOT / "evidence" / "hardware" / "hw07_20261119T1713Z" / "serial.log"
WIN = re.compile(r"#WIN,t=(\d+),prob=([\d.]+),level=(-?[\d.]+),valid=(\d)")
AUD = re.compile(r"#AUDLVL,t=(\d+),n=\d+,in_dc=(-?[\d.]+),in_ac=([\d.]+)")


def model():
    p = json.loads((ML / "models" / "model.json").read_text())
    W1, b1, w2 = np.array(p["W1"], np.float32), np.array(p["b1"], np.float32), np.array(p["w2"], np.float32)
    mean, scale = np.array(p["mean"], np.float32), np.array(p["scale"], np.float32)

    def f(X):
        Z = (X - mean) / scale
        h = np.maximum(Z @ W1.T + b1, 0)
        return 1 / (1 + np.exp(-(h @ w2 + p["b2"])))
    return f, p


def confirm(probs, thr, k=2, n=3):
    hist = []
    for q in probs:
        hist = (hist + [q >= thr])[-n:]
        if sum(hist) >= k:
            return True
    return False


def main():
    f, p = model()
    thr = p["threshold"]
    log = []
    for raw in LOG.read_text(encoding="utf-8", errors="replace").splitlines():
        if raw.startswith("#") or "\t" not in raw:
            continue
        ts, line = raw.split("\t", 1)
        log.append((dt.datetime.fromisoformat(ts).timestamp(), line))
    aud = {}
    for t, l in log:
        m = AUD.search(l)
        if m:
            aud[int(m.group(1))] = (float(m.group(2)), float(m.group(3)))
    man = {r["clip_id"]: r for r in csv.DictReader(open(ML / "manifest" / "playback_test.csv", encoding="utf-8"))}
    trials = list(csv.DictReader(open(EV / "trials.csv", encoding="utf-8")))
    quiet = [aud[int(m.group(1))][1] for t, l in log if (m := WIN.search(l)) and int(m.group(1)) in aud]
    out = []
    with featlib.Extractor() as ext:
        for tr in trials:
            t0 = int(tr["t_play_ms"]) / 1000
            t1 = t0 + float(tr["seconds"]) + 2.0
            dev = []
            for t, l in log:
                if t0 + 0.3 <= t <= t1 and (m := WIN.search(l)):
                    wt = int(m.group(1))
                    dev.append({"prob": float(m.group(2)), "level": float(m.group(3)), "valid": m.group(4) == "1",
                                "in_ac": aud.get(wt, (None, None))[1]})
            row = {"trial": int(tr["trial"]), "clip_id": tr["clip_id"], "label": tr["label"], "family": tr["family"],
                   "device_event": tr["device_event"] == "1", "device": dev}
            if tr["family"] != "silence":
                x = audio_io.load(str(ML / "data" / "raw" / man[tr["clip_id"]]["path"]), max_seconds=30)
                F = ext(audio_io.to_pcm(x))
                q = f(F) if len(F) else np.zeros(0)
                row["digital"] = {"prob": [round(float(v), 4) for v in q], "level": [round(float(v), 3) for v in F[:, 64]],
                                  "rule": bool(confirm(list(q), thr)), "clip_rms_dbfs": round(float(20 * np.log10(
                                      np.sqrt(np.mean(x.astype(np.float64) ** 2)) + 1e-12)), 1)}
            out.append(row)
    summ = {}
    for lab in ("cry", "noncry"):
        rs = [r for r in out if r["label"] == lab and "digital" in r]
        dig = [r["digital"]["rule"] for r in rs]
        devv = [r["device_event"] for r in rs]
        summ[lab] = {"n": len(rs), "digital_rule_positive": int(sum(dig)), "device_positive": int(sum(devv)),
                     "both": int(sum(a and b for a, b in zip(dig, devv))),
                     "digital_only": int(sum(a and not b for a, b in zip(dig, devv))),
                     "device_only": int(sum(b and not a for a, b in zip(dig, devv)))}
    cry_dev_levels = [w["level"] for r in out if r["label"] == "cry" for w in r["device"] if w["valid"]]
    cry_dig_levels = [v for r in out if r["label"] == "cry" and "digital" in r for v in r["digital"]["level"]]
    summ["levels"] = {"device_cry_window_level_median": float(np.median(cry_dev_levels)),
                      "device_cry_window_level_p90": float(np.percentile(cry_dev_levels, 90)),
                      "digital_cry_window_level_median": float(np.median(cry_dig_levels)),
                      "digital_cry_window_level_p90": float(np.percentile(cry_dig_levels, 90)),
                      "device_quiet_in_ac_median": float(np.median(quiet)) if quiet else None}
    (ML / "reports").mkdir(exist_ok=True)
    (ML / "reports" / "diag_hw07.json").write_text(json.dumps({"note": "DIAGNOSIS on a USED evaluation; no fitting",
                                                               "summary": summ, "trials": out}, indent=1) + "\n")
    print(json.dumps(summ, indent=1))


if __name__ == "__main__":
    main()
