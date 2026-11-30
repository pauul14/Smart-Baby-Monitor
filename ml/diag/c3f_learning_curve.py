"""PRE-CAPTURE DIAGNOSTIC (planning only; selects nothing): does adding board-domain cry GROUPS to training raise
out-of-fold cry recall? Uses only training data already captured: sim train, t30 (HW-08 train capture) and the ambient
TRAIN stream. v30f (spent), the ambient development block, the reserved ambient holdout, the test split, the final
playlist and HW-07 outcomes are never read.

Recipe = the C3E configuration w40_a1_no64 (ml/c2/c3e.py) with one change: in each CV training fold only a fraction
of the t30 CRY groups is kept (deterministic sha256 ranking per seed; t30 non-cry, sim and ambient rows unchanged).
Fraction 1.0 is the existing C3E out-of-fold file (ml/data/c3e/oof_w40_a1_no64.npz).

  python ml/diag/c3f_learning_curve.py run <frac> <seed>   CV worker (resumable per fold)
  python ml/diag/c3f_learning_curve.py report               writes ml/reports/c3f_learning_curve.json
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import sys
import time

import numpy as np

ML = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ML))
sys.path.insert(0, str(ML / "c2"))
import c3d  # noqa: E402
import c3e  # noqa: E402

OUT = ML / "data" / "c3f_lc"
W, A, F = 40, 1, "no64"
RUNS = [(0.25, 1), (0.25, 2), (0.5, 1), (0.5, 2), (0.75, 1), (0.75, 2)]
RULES = [(3, 5, 0.9), (2, 4, 0.9), (2, 3, 0.9), (3, 5, 0.8), (2, 4, 0.8)]


def keep_groups(groups, frac, seed):
    g = sorted(groups, key=lambda s: hashlib.sha256(f"c3f-lc:{seed}:{s}".encode()).hexdigest())
    return set(g[: int(round(frac * len(g)))])


def run(frac: float, seed: int) -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    Xs, ys, rid, rend = c3d.sim("train")
    dv = c3d.device(c3d.T30)
    am = c3e.ambient("train")
    fold = np.array([rend[r]["fold"] for r in rid])
    win_group = np.empty(len(dv["y"]), dtype=object)
    for t in dv["trials"]:
        win_group[t["start"]:t["end"]] = t["group"]
    cry_win = np.zeros(len(dv["y"]), bool)
    for t in dv["trials"]:
        if t["cry"]:
            cry_win[t["start"]:t["end"]] = True
    fn = OUT / f"oof_f{frac}_s{seed}.npz"
    if fn.exists():
        z = np.load(fn)
        pd, pa = z["dev"], z["amb"]
    else:
        pd, pa = np.full(len(dv["y"]), np.nan), np.full(len(am["X"]), np.nan)
    t0 = time.time()
    for k in range(5):
        hd, ha = dv["fold"] == k, am["fold"] == k
        if not (np.isnan(pd[hd]).any() or np.isnan(pa[ha]).any()):
            continue
        tr_cry = {t["group"] for t in dv["trials"] if t["cry"] and t["fold"] != k}
        kept = keep_groups(tr_cry, frac, seed)
        md = (dv["fold"] != k) & (~cry_win | np.isin(win_group, list(kept)))
        Xt, yt = c3e.rows_for(Xs, ys, (fold != k) & (ys >= 0), dv, md, W, am, am["fold"] != k, A, F)
        m, mean, scale = c3e.S.fit(Xt, yt, c3e.H, c3e.ALPHA)
        pd[hd] = c3e.S.predict(m, mean, scale, c3e.inputs(dv["X"][hd], F))
        pa[ha] = c3e.S.predict(m, mean, scale, c3e.inputs(am["X"][ha], F))
        np.savez(fn, dev=pd, amb=pa)
        print(f"f{frac} s{seed} fold {k}: kept {len(kept)}/{len(tr_cry)} cry groups, {len(yt)} rows, "
              f"{time.time() - t0:.0f}s", flush=True)
    return 0


def summarize(pd, pa, dv, am):
    out = {}
    for k, n, thr in RULES:
        d = c3d.dev_metrics(pd, dv["trials"], thr, k, n)
        a = c3e.amb_metrics(pa, am["group"], thr, k, n)
        out[f"{k}/{n}@{thr}"] = {"t30_cry_recall": round(d["recall"], 3), "tp": d["tp"], "fn": d["fn"],
                                 "t30_noncry_fp": d["fp"], "ambient_episodes_60min": a["episodes"]}
    return out


def report() -> int:
    dv = c3d.device(c3d.T30)
    am = c3e.ambient("train")
    rep = {"note": "PRE-CAPTURE planning diagnostic on training data only; out-of-fold; selects nothing",
           "recipe": f"C3E w{W}_a{A}_{F}; fraction = share of the t30 cry groups of each CV training fold kept",
           "n_t30_cry_trials": sum(t["cry"] for t in dv["trials"]), "runs": {}}
    z = np.load(ML / "data" / "c3e" / "oof_w40_a1_no64.npz")
    rep["runs"]["f1.0"] = summarize(z["dev"], z["amb"], dv, am)
    for frac, seed in RUNS:
        fn = OUT / f"oof_f{frac}_s{seed}.npz"
        if not fn.exists():
            continue
        z = np.load(fn)
        if np.isnan(z["dev"]).any() or np.isnan(z["amb"]).any():
            continue
        rep["runs"][f"f{frac}_s{seed}"] = summarize(z["dev"], z["amb"], dv, am)
    (ML / "reports" / "c3f_learning_curve.json").write_text(json.dumps(rep, indent=1) + "\n")
    for name, r in rep["runs"].items():
        print(name, {k: (v["t30_cry_recall"], v["t30_noncry_fp"], v["ambient_episodes_60min"]) for k, v in r.items()})
    return 0


if __name__ == "__main__":
    if sys.argv[1] == "run":
        sys.exit(run(float(sys.argv[2]), int(sys.argv[3])))
    sys.exit(report())
