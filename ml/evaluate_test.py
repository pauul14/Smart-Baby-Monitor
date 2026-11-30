"""One-shot offline evaluation of the FROZEN model on the held-out test split (dataset audio,
digital path - not the on-device acoustic test, which is evidence E1 in tools/hw/).

Refuses to run unless ml/freeze.py --verify passes. Reports window-level and clip-level
(k-of-n confirmation, same rule as the firmware) confusion matrices, precision, recall,
F1, false positives per category, and the worst failures.
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys
from collections import defaultdict

import numpy as np

ML = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ML))


def confirm(probs, thr, k=2, n=3):
    hist = []
    for p in probs:
        hist = (hist + [p >= thr])[-n:]
        if sum(hist) >= k:
            return True
    return False


def cm(y, yh):
    tp = int(np.sum((y == 1) & (yh == 1))); fp = int(np.sum((y == 0) & (yh == 1)))
    fn = int(np.sum((y == 1) & (yh == 0))); tn = int(np.sum((y == 0) & (yh == 0)))
    pr = tp / (tp + fp) if tp + fp else 0.0; rc = tp / (tp + fn) if tp + fn else 0.0
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn, "precision": pr, "recall": rc,
            "f1": 2 * pr * rc / (pr + rc) if pr + rc else 0.0}


def main() -> int:
    if subprocess.run([sys.executable, str(ML / "freeze.py"), "--verify"]).returncode != 0:
        print("refusing: pipeline not frozen or changed since freeze")
        return 2
    from test_model_parity_helper import prob  # noqa: E402  (same math as firmware)
    p = json.loads((ML / "models" / "model.json").read_text())
    d = np.load(ML / "data" / "cache" / "features_test.npz")
    pr = prob(p, d["X"])
    thr = p["threshold"]
    rep = {"model_id": p["model_id"], "threshold": thr, "note": "dataset audio (digital); not on-device evidence"}
    for v in ("clean", "dev"):
        m = d["variant"] == v
        rep[f"window_{v}"] = cm(d["y"][m], (pr[m] >= thr).astype(int))
        clips = defaultdict(list)
        for c, y, cat, w, q in zip(d["clip"][m], d["y"][m], d["category"][m], d["window"][m], pr[m]):
            clips[c].append((w, q, y, cat))
        cy, ch, cats, worst = [], [], defaultdict(lambda: [0, 0]), []
        for c, rows in clips.items():
            rows.sort()
            y = rows[0][2]; det = confirm([r[1] for r in rows], thr)
            cy.append(y); ch.append(int(det))
            if y == 0:
                cats[rows[0][3]][0] += det; cats[rows[0][3]][1] += 1
            if det != y:
                worst.append({"clip": c, "label": int(y), "max_prob": float(max(r[1] for r in rows)), "category": rows[0][3]})
        rep[f"clip_{v}"] = cm(np.array(cy), np.array(ch))
        rep[f"clip_{v}_fp_by_category"] = {k: f"{a}/{b}" for k, (a, b) in sorted(cats.items()) if a}
        rep[f"clip_{v}_failures"] = sorted(worst, key=lambda x: -abs(x["max_prob"] - 0.5))[:15]
    out = ML / "reports" / "test_report_offline.json"
    out.write_text(json.dumps(rep, indent=2) + "\n")
    print(json.dumps({k: rep[k] for k in rep if k.startswith(("window", "clip_clean", "clip_dev")) and "fail" not in k}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
