"""Candidate C3D = C3 (BMFEAT2, MLP 72-48-1, alpha 0.01) trained on C3 sim renditions + HW-08 t30 device windows.
Protocol: ml/c2/BENCHMARK.md section "Candidate C3D" (declared before this script produced anything; its hash is in
ml/reports/c3d_protocol_declared.json).

  python ml/c2/c3d.py oof <w>     5-fold group-CV worker for one device weight (resumable per fold)
  python ml/c2/c3d.py select      selection of w and operating points R/S from the OOF predictions (train split only)
  python ml/c2/c3d.py validate    retrain once on all train data, score ONCE on v30f device validation + sim validation

The test split, the final-evaluation playlist and HW-07 outcomes are never read. No firmware source is written.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import pathlib
import sys
import time

import numpy as np

os.environ["CAND"] = "c3"
ML = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ML))
sys.path.insert(0, str(ML / "c2"))
import select_c2 as S  # noqa: E402
from test_model_parity_helper import prob as np_prob  # noqa: E402

OUT = ML / "data" / "c3d"
DEV = ML / "data" / "device"
T30 = DEV / "20261120T0708Zt30" / "features_aligned.npz"
V30 = DEV / "20261120T0708Zv30f" / "features.npz"
H, ALPHA = 48, 1e-2
WEIGHTS = [0, 10, 40]
R_CAPS = {"dev_fa_max": 2, "playback_fa": 0.025, "clean_fa": 0.015}
S_CAPS = {"dev_fa_max": 0, "playback_fa": 0.012, "clean_fa": 0.008}
BASE_ONDEVICE_REF = {"source": "HW-07 (USED evaluation; different clips; baseline image; non-matched)",
                     "cry_recall": "6/24 = 0.25", "false_alarms": "0/37"}


def fold_of(group: str) -> int:                    # == ml/c2/build.fold_of
    return int(hashlib.sha256(group.encode()).hexdigest(), 16) % 5


def is_cry_cat(cat: str) -> bool:
    return cat.startswith("infant_cry") or cat == "crying_baby"


def device(path: pathlib.Path):
    """Windows ordered by trial (capture order) then window index, plus trial table."""
    a = np.load(path, allow_pickle=True)
    clips = list(dict.fromkeys(a["clip"].tolist()))
    order, trials = [], []
    for c in clips:
        idx = np.where(a["clip"] == c)[0]
        idx = idx[np.argsort(a["window"][idx], kind="stable")]
        y = a["y"][idx]
        cry = bool((y != 0).any())
        assert cry == is_cry_cat(str(a["category"][idx[0]])), c
        s = len(order)
        order.extend(idx.tolist())
        trials.append({"clip": c, "group": str(a["group"][idx[0]]), "cry": cry, "start": s, "end": len(order),
                       "seconds": len(idx) * 1.024, "fold": fold_of(str(a["group"][idx[0]]))})
    o = np.array(order)
    keep = a["keep"][o] if "keep" in a.files else np.zeros(len(o), bool)
    return {"X": a["X"][o].astype(np.float64), "y": a["y"][o].astype(int), "keep": keep, "trials": trials,
            "fold": np.array([fold_of(str(g)) for g in a["group"][o]]), "feature_version": str(a["feature_version"])}


def sim(split):
    X, y, rid, rend = S.load(split)
    o = np.argsort(rid, kind="stable")
    return X[o], y[o], rid[o], rend


def dev_metrics(p, trials, thr, k, n, select=None):
    tp = fn = fp = tn = 0
    sec = 0.0
    for t in trials:
        if select is not None and not select(t):
            continue
        pos = S.fires(p[t["start"]:t["end"]], thr, k, n)
        if t["cry"]:
            tp += pos
            fn += not pos
        else:
            fp += pos
            tn += not pos
            sec += t["seconds"]
    return {"tp": tp, "fn": fn, "fp": fp, "tn": tn, "recall": tp / (tp + fn) if tp + fn else 0.0,
            "precision": tp / (tp + fp) if tp + fp else 0.0, "fa_rate": fp / (fp + tn) if fp + tn else 0.0,
            "fa_per_hour": fp / (sec / 3600) if sec else 0.0, "noncry_seconds": round(sec, 1)}


def wilson(k, n, z=1.96):
    if n == 0:
        return [0.0, 1.0]
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0.0, c - h), 3), round(min(1.0, c + h), 3)]


def train_rows(Xs, ys, ms, dv, md, w):
    """Sim rows (mask ms, labels >= 0) + device kept rows (mask md) replicated w times."""
    Xa, ya = [Xs[ms]], [ys[ms]]
    if w > 0:
        di = np.where(md & dv["keep"] & (dv["y"] >= 0))[0]
        di = np.repeat(di, w)
        Xa.append(dv["X"][di])
        ya.append(dv["y"][di])
    return np.concatenate(Xa), np.concatenate(ya)


def oof(w: int) -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    Xs, ys, rid, rend = sim("train")
    dv = device(T30)
    assert dv["feature_version"] == "BMFEAT2"
    fold = np.array([rend[r]["fold"] for r in rid])
    kind = np.array([rend[r]["kind"] for r in rid])
    bench = np.isin(kind, ["B0", "B1", "B2", "B3"])
    fn = OUT / f"oof_w{w}.npz"
    if fn.exists():
        z = np.load(fn)
        ps, pd = z["sim"], z["dev"]
    else:
        ps, pd = np.full(len(ys), np.nan), np.full(len(dv["y"]), np.nan)
    t0 = time.time()
    for f in range(5):
        hs, hd = (fold == f) & bench, dv["fold"] == f
        if not (np.isnan(ps[hs]).any() or np.isnan(pd[hd]).any()):
            continue
        Xt, yt = train_rows(Xs, ys, (fold != f) & (ys >= 0), dv, dv["fold"] != f, w)
        m, mean, scale = S.fit(Xt, yt, H, ALPHA)
        ps[hs] = S.predict(m, mean, scale, Xs[hs])
        pd[hd] = S.predict(m, mean, scale, dv["X"][hd])
        np.savez(fn, sim=ps, dev=pd)
        print(f"w{w} fold {f}: {len(yt)} rows, {m.n_iter_} iters, {time.time() - t0:.0f}s", flush=True)
    return 0


def grid_rows(ps, rid, rend, pd, trials, w):
    rows = []
    for (k, n) in S.RULES:
        for thr in S.THRESHOLDS:
            rows.append({"w": w, "k": k, "n": n, "thr": thr,
                         "D30": dev_metrics(pd, trials, thr, k, n),
                         "playback": S.rule_metrics(ps, rid, rend, S.PLAYBACK, thr, k, n),
                         "clean": S.rule_metrics(ps, rid, rend, ("B0",), thr, k, n)})
    return rows


def feasible(r, caps):
    return (r["D30"]["fp"] <= caps["dev_fa_max"] and r["playback"]["fa_rate"] <= caps["playback_fa"]
            and r["clean"]["fa_rate"] <= caps["clean_fa"])


RULE_RANK = {r: i for i, r in enumerate(S.RULES)}


def key(r):
    return (r["D30"]["recall"], r["playback"]["recall"], -r["w"], -RULE_RANK[(r["k"], r["n"])], r["thr"])


def select() -> int:
    _, _, rid, rend = sim("train")
    kind = np.array([rend[r]["kind"] for r in rid])
    bench = np.isin(kind, ["B0", "B1", "B2", "B3"])
    dv = device(T30)
    rows = []
    for w in WEIGHTS:
        z = np.load(OUT / f"oof_w{w}.npz")
        assert not np.isnan(z["sim"][bench]).any() and not np.isnan(z["dev"]).any(), f"OOF incomplete for w={w}"
        rows += grid_rows(z["sim"][bench], rid[bench], rend, z["dev"], dv["trials"], w)
    okR = [r for r in rows if feasible(r, R_CAPS)]
    R = max(okR, key=key) if okR else None
    Sp = None
    if R is not None:
        okS = [r for r in rows if r["w"] == R["w"] and feasible(r, S_CAPS)]
        Sp = max(okS, key=key) if okS else None
    # documented trade-off: for the chosen w, best D30 recall at each D30 false-alarm count (NO sim caps applied;
    # the sim playback/clean false-alarm rates of each point are reported alongside)
    curve = []
    if R is not None:
        for fa in range(0, 8):
            c = [r for r in rows if r["w"] == R["w"] and r["D30"]["fp"] <= fa]
            if c:
                b = max(c, key=key)
                curve.append({"D30_fa_max": fa, "k": b["k"], "n": b["n"], "thr": b["thr"], "D30": b["D30"],
                              "playback": b["playback"], "clean": b["clean"]})
    per_w = {f"w{w}": max([r for r in okR if r["w"] == w], key=key, default=None) for w in WEIGHTS}
    out = {"protocol": "ml/c2/BENCHMARK.md 'Candidate C3D'", "model": {"h": H, "alpha": ALPHA},
           "R_caps": R_CAPS, "S_caps": S_CAPS, "R": R, "S": Sp, "n_feasible_R": len(okR), "per_w_best_R": per_w,
           "tradeoff_curve_chosen_w": curve,
           "D30": {"cry_trials": sum(t["cry"] for t in dv["trials"]), "noncry_trials": sum(not t["cry"] for t in dv["trials"])}}
    (ML / "reports" / "c3d_selection.json").write_text(json.dumps(out, indent=1) + "\n")
    brief = lambda r: None if r is None else {"w": r["w"], "rule": f'{r["k"]}/{r["n"]}', "thr": r["thr"],  # noqa: E731
                                              **{c: {m: round(r[c][m], 3) for m in ("recall", "fa_rate", "fp", "tp")}
                                                 for c in ("D30", "playback", "clean")}}
    print(json.dumps({"R": brief(R), "S": brief(Sp), "per_w": {k: brief(v) for k, v in per_w.items()}}, indent=1))
    print("curve:", [(c["D30_fa_max"], f'{c["k"]}/{c["n"]}@{c["thr"]}', round(c["D30"]["recall"], 3),
                      round(c["playback"]["recall"], 3), round(c["playback"]["fa_rate"], 4)) for c in curve])
    return 0


def validate() -> int:
    rep_path = ML / "reports" / "c3d_validation.json"
    if rep_path.exists():
        print("c3d_validation.json exists: validation is scored ONCE; refusing to re-score")
        return 2
    sel = json.loads((ML / "reports" / "c3d_selection.json").read_text())
    if sel["R"] is None:
        print("no feasible R point in CV: C3D not credible, nothing validated")
        return 2
    w = sel["R"]["w"]
    Xs, ys, _, _ = sim("train")
    dt = device(T30)
    Xt, yt = train_rows(Xs, ys, ys >= 0, dt, np.ones(len(dt["y"]), bool), w)
    m, mean, scale = S.fit(Xt, yt, H, ALPHA)
    params = {"mean": mean.astype(np.float32).tolist(), "scale": scale.astype(np.float32).tolist(),
              "W1": m.coefs_[0].T.astype(np.float32).tolist(), "b1": m.intercepts_[0].astype(np.float32).tolist(),
              "w2": m.coefs_[1][:, 0].astype(np.float32).tolist(), "b2": float(m.intercepts_[1][0]),
              "hidden": H, "alpha": ALPHA, "device_weight": w, "feature_version": "BMFEAT2", "pipeline": "C3D",
              "training_rows": int(len(yt)),
              "points": {p: {"threshold": sel[p]["thr"], "k": sel[p]["k"], "n": sel[p]["n"]}
                         for p in ("R", "S") if sel[p] is not None}}
    params["model_id"] = "cry-c3d-" + hashlib.sha256(json.dumps(params, sort_keys=True).encode()).hexdigest()[:10]
    # (1) device validation v30f
    dv = device(V30)
    assert dv["feature_version"] == "BMFEAT2"
    pv = np_prob(params, dv["X"])
    # (2) sim validation (second use of these renditions) + matched frozen baseline on BMFEAT1 renditions
    Xv, _, rv, rendv = sim("val")
    pc = np_prob(params, Xv)
    base = json.loads((ML / "models" / "model.json").read_text())
    Xb = np.load(ML / "data" / "c2" / "val.npz")
    ob = np.argsort(Xb["rid"], kind="stable")
    assert np.array_equal(Xb["rid"][ob], rv), "baseline and candidate renditions differ"
    pb = np_prob(base, Xb["X"][ob])
    kinds = {"B0": ("B0",), "B1": ("B1",), "B2": ("B2",), "B3": ("B3",), "playback_B1_B3": S.PLAYBACK}
    simscore = lambda p, t, k, n: {nm: S.rule_metrics(p, rv, rendv, kk, t, k, n) for nm, kk in kinds.items()}  # noqa: E731
    base_m = simscore(pb, base["threshold"], 2, 3)
    rep = {"note": "C3D scored ONCE (protocol ml/c2/BENCHMARK.md 'Candidate C3D'); test split, final playlist and "
                   "HW-07 outcomes not used; no firmware source written",
           "model_id": params["model_id"], "device_weight": w,
           "device_v30f": {"session": "20261120T0708Zv30f", "distance_cm": 29.7, "volume_pct": 100,
                           "microphone": "onboard M1 (PROVISIONAL)", "cry_trials": sum(t["cry"] for t in dv["trials"]),
                           "noncry_trials": sum(not t["cry"] for t in dv["trials"])},
           "baseline_ondevice_reference": BASE_ONDEVICE_REF,
           "sim_validation_baseline": {"model_id": base["model_id"], "threshold": base["threshold"], "k": 2, "n": 3,
                                       "metrics": base_m},
           "points": {}}
    for p in ("R", "S"):
        if sel[p] is None:
            continue
        t, k, n = sel[p]["thr"], sel[p]["k"], sel[p]["n"]
        d = dev_metrics(pv, dv["trials"], t, k, n)
        d["recall_ci95"] = wilson(d["tp"], d["tp"] + d["fn"])
        d["fa_rate_ci95"] = wilson(d["fp"], d["fp"] + d["tn"])
        d["by_category_missed"] = [tr["clip"] for tr in dv["trials"] if tr["cry"]
                                   and not S.fires(pv[tr["start"]:tr["end"]], t, k, n)]
        d["false_alarm_trials"] = [tr["clip"] for tr in dv["trials"] if not tr["cry"]
                                   and S.fires(pv[tr["start"]:tr["end"]], t, k, n)]
        sm = simscore(pc, t, k, n)
        rep["points"][p] = {"threshold": t, "k": k, "n": n, "cv": {c: sel[p][c] for c in ("D30", "playback", "clean")},
                            "device_v30f": d, "sim_validation": sm}
    r = rep["points"]["R"]
    a = r["device_v30f"]["recall_ci95"][0] > 0.25
    b = r["device_v30f"]["fp"] <= 2
    c = (r["sim_validation"]["playback_B1_B3"]["fa_rate"] <= base_m["playback_B1_B3"]["fa_rate"]
         and r["sim_validation"]["B0"]["precision"] >= base_m["B0"]["precision"] - 0.02)
    rep["credibility_R"] = {"a_recall_lower95_gt_0.25": bool(a), "b_device_fa_le_2_of_25": bool(b),
                            "c_sim_fa_and_clean_precision_vs_baseline": bool(c), "credible": bool(a and b and c),
                            "meaning": "merits a preregistered hardware evaluation; NOT a performance claim"}
    lab = dv["y"] >= 0
    if lab.any():
        from sklearn.metrics import average_precision_score
        rep["device_v30f_window_ap_info"] = float(average_precision_score(dv["y"][lab], pv[lab]))
    rep_path.write_text(json.dumps(rep, indent=1) + "\n")
    (ML / "c2" / "model_c3d.json").write_text(json.dumps(params) + "\n")
    show = lambda mm: {kk: (round(v, 3) if isinstance(v, float) else v) for kk, v in mm.items()  # noqa: E731
                       if kk in ("tp", "fn", "fp", "tn", "recall", "precision", "fa_rate", "fa_per_hour",
                                 "recall_ci95", "fa_rate_ci95")}
    print("model", params["model_id"], "w", w)
    for p, v in rep["points"].items():
        print(p, f'{v["k"]}/{v["n"]}@{v["threshold"]}', "DEVICE", show(v["device_v30f"]))
        print("   sim playback", show(v["sim_validation"]["playback_B1_B3"]), "B0", show(v["sim_validation"]["B0"]))
        print("   missed:", v["device_v30f"]["by_category_missed"], "FA:", v["device_v30f"]["false_alarm_trials"])
    print("baseline sim playback", show(base_m["playback_B1_B3"]), "B0", show(base_m["B0"]))
    print("credibility R", rep["credibility_R"])
    return 0


if __name__ == "__main__":
    cmd = sys.argv[1]
    sys.exit(oof(int(sys.argv[2])) if cmd == "oof" else select() if cmd == "select" else validate())
