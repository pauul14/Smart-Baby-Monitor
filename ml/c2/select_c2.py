"""C2 selection by 5-fold GROUP cross-validation on the TRAIN split only (ml/c2/BENCHMARK.md). Resumable per fold.

For each model config and fold: train on the other folds' windows (all rendition kinds, labels 0/1), predict every
window of the held-out fold's benchmark-like renditions (B0..B3). Then the streaming rule grid is applied to the
out-of-fold probabilities and the BENCHMARK selection rule picks (config, threshold, k, n).
Writes ml/data/c2/oof_<cfg>.npy (checkpoints) and ml/reports/c2_selection.json.
"""
from __future__ import annotations

import json
import pathlib
import sys
import time
import warnings

import os

import numpy as np
from sklearn.exceptions import ConvergenceWarning
from sklearn.neural_network import MLPClassifier

ML = pathlib.Path(__file__).resolve().parents[1]
CAND = os.environ.get("CAND", "c2")
D = ML / "data" / CAND
SEED = 182
CONFIGS = [(32, 1e-3), (32, 1e-2), (48, 1e-3), (48, 1e-2)]
THRESHOLDS = [round(t, 2) for t in np.arange(0.30, 0.951, 0.05)] + ([0.97, 0.98, 0.99] if CAND == "c3" else [])  # amendment 3
RULES = [(3, 5), (2, 3), (2, 4), (1, 1)]          # strict -> loose (tie-break order)
FA_PLAYBACK, FA_CLEAN = 0.012, 0.008          # BENCHMARK.md amendment 2
PLAYBACK = ("B1", "B2", "B3")


def load(split):
    d = np.load(D / f"{split}.npz")
    rend = json.loads((D / f"{split}_rend.json").read_text())
    return d["X"], d["y"], d["rid"], rend


def make_model(h, alpha):
    return MLPClassifier(hidden_layer_sizes=(h,), alpha=alpha, max_iter=200, batch_size=256, learning_rate_init=1e-3,
                         n_iter_no_change=8, tol=1e-4, random_state=SEED)


def fit(X, y, h, alpha):
    mean = X.mean(axis=0)
    scale = X.std(axis=0)
    scale[scale < 1e-6] = 1.0
    Z = (X - mean) / scale
    rng = np.random.default_rng(SEED)
    pos, neg = np.where(y == 1)[0], np.where(y == 0)[0]
    rep = rng.choice(pos, size=max(0, len(neg) - len(pos)), replace=True)
    idx = np.concatenate([np.arange(len(y)), rep])
    m = make_model(h, alpha)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", ConvergenceWarning)
        m.fit(Z[idx], y[idx])
    return m, mean, scale


def predict(m, mean, scale, X):
    return m.predict_proba((X - mean) / scale)[:, 1]


def fires(probs: np.ndarray, thr: float, k: int, n: int) -> bool:
    hits = (probs >= thr).astype(int)
    if len(hits) < 1:
        return False
    c = np.convolve(hits, np.ones(n, int), mode="full")[: len(hits)]   # trailing-window counts, like the firmware
    return bool((c >= k).any())


def rule_metrics(prob, rid, rend, kinds, thr, k, n):
    """Clip-level metrics for renditions of the given kinds."""
    tp = fn = fp = tn = 0
    hours = 0.0
    starts = np.searchsorted(rid, np.arange(len(rend)))
    ends = np.searchsorted(rid, np.arange(len(rend)), side="right")
    for r, info in enumerate(rend):
        if info["kind"] not in kinds or ends[r] == starts[r]:
            continue
        pos = fires(prob[starts[r]:ends[r]], thr, k, n)
        if info["label"] == "cry":
            tp += pos
            fn += not pos
        else:
            fp += pos
            tn += not pos
            hours += info["seconds"] / 3600
    rec = tp / (tp + fn) if tp + fn else 0.0
    prec = tp / (tp + fp) if tp + fp else 0.0
    return {"tp": tp, "fn": fn, "fp": fp, "tn": tn, "recall": rec, "precision": prec,
            "fa_rate": fp / (fp + tn) if fp + tn else 0.0, "fa_per_hour": fp / hours if hours else 0.0}


def main() -> int:
    X, y, rid, rend = load("train")
    order = np.argsort(rid, kind="stable")
    X, y, rid = X[order], y[order], rid[order]
    fold = np.array([rend[r]["fold"] for r in rid])
    kind = np.array([rend[r]["kind"] for r in rid])
    bench = np.isin(kind, ["B0", "B1", "B2", "B3"])
    lab = y >= 0
    print("train windows", len(y), "labelled", int(lab.sum()), "cry", int((y == 1).sum()))
    t0 = time.time()
    only = None
    if len(sys.argv) >= 4 and sys.argv[1] == "oof":          # parallel worker: one config, OOF only
        only = (int(sys.argv[2]), float(sys.argv[3]))
    for h, alpha in CONFIGS:
        if only is not None and (h, alpha) != only:
            continue
        fn = D / f"oof_h{h}_a{alpha}.npy"
        oof = np.load(fn) if fn.exists() else np.full(len(y), np.nan, np.float32)
        for f in range(5):
            held = (fold == f) & bench
            if not np.isnan(oof[held]).any():
                continue
            tr = (fold != f) & lab
            m, mean, scale = fit(X[tr], y[tr], h, alpha)
            oof[held] = predict(m, mean, scale, X[held])
            np.save(fn, oof)
            print(f"h{h} a{alpha} fold {f}: {m.n_iter_} iters, {time.time() - t0:.0f}s")
    if only is not None:
        return 0
    # selection grid
    sel = bench
    res = []
    for h, alpha in CONFIGS:
        oof = np.load(D / f"oof_h{h}_a{alpha}.npy")
        p, r_ = oof[sel], rid[sel]
        for (k, n) in RULES:
            for thr in THRESHOLDS:
                pb = rule_metrics(p, r_, rend, PLAYBACK, thr, k, n)
                cl = rule_metrics(p, r_, rend, ("B0",), thr, k, n)
                res.append({"h": h, "alpha": alpha, "k": k, "n": n, "thr": thr, "playback": pb, "clean": cl})
    ok = [r for r in res if r["playback"]["fa_rate"] <= FA_PLAYBACK and r["clean"]["fa_rate"] <= FA_CLEAN]
    rule_rank = {r: i for i, r in enumerate(RULES)}
    key = lambda r: (r["playback"]["recall"], -r["h"], -rule_rank[(r["k"], r["n"])], r["thr"])  # noqa: E731
    best = max(ok, key=key) if ok else None
    fallback = None
    if best is None:            # BENCHMARK.md amendment 3: predeclared fallback, reported as NOT meeting the targets
        fb = [r for r in res if r["playback"]["fa_rate"] <= 0.025 and r["clean"]["fa_rate"] <= 0.015]
        fallback = max(fb, key=key) if fb else None
    out = {"rule": "max pooled playback recall s.t. FA <= 1.2% playback and <= 0.8% clean (OOF, train split)",
           "selected": best, "n_feasible": len(ok), "fallback_rule": "FA <= 2.5% playback and <= 1.5% clean",
           "fallback": fallback, "candidate": CAND,
           "per_config_best": {f"h{h}_a{a}": max([r for r in ok if r["h"] == h and r["alpha"] == a],
                                                key=lambda r: r["playback"]["recall"], default=None)
                               for h, a in CONFIGS}}
    (ML / "reports" / f"{CAND}_selection.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({"selected": best, "fallback": fallback}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
