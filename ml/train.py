"""Train candidate cry/non-cry window classifiers, select on VALIDATION only, export to C.

- Inputs: ml/data/cache/features_{train,val}.npz (BMFEAT1). The test split is never read here.
- Standardisation (mean/scale) from training windows only.
- Candidates: logistic regression (class-balanced) and small MLPs (cry windows
  oversampled to balance classes). Selection: average precision on validation windows
  (clean + device-like variants). Threshold: maximises F1 on validation device-like
  ('dev') windows.
- Export: src/audio/cry_model_data.h (+ ml/models/model.json, ml/reports/val_report.json).

Usage: .venv\\Scripts\\python ml\\train.py
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import sys
import warnings

import numpy as np
from sklearn.exceptions import ConvergenceWarning
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, confusion_matrix, f1_score, precision_score, recall_score
from sklearn.neural_network import MLPClassifier

ML = pathlib.Path(__file__).resolve().parent
ROOT = ML.parent
CACHE = ML / "data" / "cache"
SEED = 182


def load(split):
    d = np.load(CACHE / f"features_{split}.npz", allow_pickle=False)
    return {k: d[k] for k in d.files}


def metrics(y, p, thr):
    yh = (p >= thr).astype(int)
    tn, fp, fn, tp = confusion_matrix(y, yh, labels=[0, 1]).ravel()
    return {"threshold": float(thr), "tp": int(tp), "fp": int(fp), "tn": int(tn), "fn": int(fn),
            "precision": float(precision_score(y, yh, zero_division=0)), "recall": float(recall_score(y, yh, zero_division=0)),
            "f1": float(f1_score(y, yh, zero_division=0)), "ap": float(average_precision_score(y, p))}


def best_threshold(y, p):
    grid = np.round(np.arange(0.05, 0.96, 0.01), 2)
    f1s = [f1_score(y, (p >= t).astype(int), zero_division=0) for t in grid]
    return float(grid[int(np.argmax(f1s))])


def candidates():
    for C in (0.03, 0.1, 0.3, 1.0):
        yield f"logreg_C{C}", LogisticRegression(C=C, class_weight="balanced", max_iter=3000, random_state=SEED)
    for h in (8, 16, 32):
        for alpha in (1e-3, 1e-2, 1e-1):
            yield f"mlp_h{h}_a{alpha}", MLPClassifier(hidden_layer_sizes=(h,), alpha=alpha, max_iter=600,
                                                      random_state=SEED, learning_rate_init=1e-3)


def load_device(session: str) -> dict:
    """Device-captured TRAINING windows (tools/hw/capture_training.py). Cry windows keep the same
    loudness rule as dataset windows (within 3 nats of the clip's loudest window)."""
    d = dict(np.load(ML / "data" / "device" / session / "features.npz"))
    keep = np.ones(len(d["y"]), bool)
    for c in set(d["clip"][d["y"] == 1]):
        m = d["clip"] == c
        keep[m] = d["X"][m, 64] >= d["X"][m, 64].max() - 3.0
    return {k: v[keep] for k, v in d.items()}


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--device-session", action="append", default=[])
    args = ap.parse_args()
    tr, va = load("train"), load("val")
    for s in args.device_session:
        dv = load_device(s)
        tr = {"X": np.concatenate([tr["X"], dv["X"]]), "y": np.concatenate([tr["y"], dv["y"]])}
        print(f"device session {s}: +{len(dv['y'])} training windows ({int(dv['y'].sum())} cry)")
    mean = tr["X"].mean(axis=0)
    scale = tr["X"].std(axis=0)
    scale[scale < 1e-6] = 1.0
    Ztr = (tr["X"] - mean) / scale
    Zva = (va["X"] - mean) / scale
    # oversample cry windows for the MLPs
    rng = np.random.default_rng(SEED)
    pos, neg = np.where(tr["y"] == 1)[0], np.where(tr["y"] == 0)[0]
    rep = rng.choice(pos, size=max(0, len(neg) - len(pos)), replace=True)
    bal = np.concatenate([np.arange(len(tr["y"])), rep])
    results, models = [], {}
    for name, m in candidates():
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", ConvergenceWarning)
            if name.startswith("mlp"):
                m.fit(Ztr[bal], tr["y"][bal])
            else:
                m.fit(Ztr, tr["y"])
        p = m.predict_proba(Zva)[:, 1]
        ap = average_precision_score(va["y"], p)
        results.append({"name": name, "val_ap": float(ap)})
        models[name] = m
        print(f"{name:22s} val AP {ap:.4f}")
    best = max(results, key=lambda r: r["val_ap"])
    m = models[best["name"]]
    p_va = m.predict_proba(Zva)[:, 1]
    dev = va["variant"] == "dev"
    thr = best_threshold(va["y"][dev], p_va[dev])
    rep = {"selected": best["name"], "candidates": results, "threshold_rule": "max F1 on validation 'dev' windows",
           "val_all": metrics(va["y"], p_va, thr), "val_clean": metrics(va["y"][~dev], p_va[~dev], thr),
           "val_dev": metrics(va["y"][dev], p_va[dev], thr), "per_category_val_dev_fp_rate": {}}
    for cat in sorted(set(va["category"][dev & (va["y"] == 0)])):
        sel = dev & (va["category"] == cat)
        rep["per_category_val_dev_fp_rate"][cat] = float(np.mean(p_va[sel] >= thr))
    # export
    if best["name"].startswith("mlp"):
        W1 = m.coefs_[0].T.astype(np.float32)       # hidden x in
        b1 = m.intercepts_[0].astype(np.float32)
        w2 = m.coefs_[1][:, 0].astype(np.float32)
        b2 = float(m.intercepts_[1][0])
    else:
        W1 = np.zeros((0, 72), np.float32)
        b1 = np.zeros(0, np.float32)
        w2 = m.coef_[0].astype(np.float32)
        b2 = float(m.intercept_[0])
    params = {"mean": mean.astype(np.float32).tolist(), "scale": scale.astype(np.float32).tolist(),
              "W1": W1.tolist(), "b1": b1.tolist(), "w2": w2.tolist(), "b2": b2, "threshold": thr,
              "hidden": int(W1.shape[0]), "feature_version": "BMFEAT1", "selected": best["name"]}
    blob = json.dumps(params, sort_keys=True).encode()
    model_id = "cry-" + hashlib.sha256(blob).hexdigest()[:10]
    params["model_id"] = model_id
    (ML / "models").mkdir(exist_ok=True)
    (ML / "models" / "model.json").write_text(json.dumps(params) + "\n", encoding="utf-8")
    write_header(params)
    (ML / "reports").mkdir(exist_ok=True)
    rep["model_id"] = model_id
    (ML / "reports" / "val_report.json").write_text(json.dumps(rep, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: rep[k] for k in ("selected", "model_id", "val_clean", "val_dev")}, indent=2))
    return 0


def fmt(a):
    return ", ".join(f"{float(v):.9g}f" for v in np.asarray(a, dtype=np.float32).ravel())


def write_header(p):
    h = p["hidden"]
    out = ROOT / "src" / "audio" / "cry_model_data.h"
    out.write_text(
        "/* GENERATED by ml/train.py - do not edit. Model %s, features %s. */\n"
        "#ifndef BM_CRY_MODEL_DATA_H\n#define BM_CRY_MODEL_DATA_H\n"
        "#define BM_MODEL_ID \"%s\"\n#define BM_MODEL_IN 72\n#define BM_MODEL_HIDDEN %d\n"
        "#define BM_MODEL_THRESHOLD %.2ff\n"
        "static const float bm_model_mean[72] = {%s};\n"
        "static const float bm_model_scale[72] = {%s};\n"
        "%s"
        "static const float bm_model_w2[%d] = {%s};\n"
        "static const float bm_model_b2 = %.9gf;\n#endif\n" % (
            p["model_id"], p["feature_version"], p["model_id"], h, p["threshold"], fmt(p["mean"]), fmt(p["scale"]),
            ("static const float bm_model_w1[%d] = {%s};\nstatic const float bm_model_b1[%d] = {%s};\n"
             % (h * 72, fmt(p["W1"]), h, fmt(p["b1"]))) if h else "",
            h if h else 72, fmt(p["w2"]), p["b2"]),
        encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
