"""Candidate C3E = C3D recipe + continuous ambient negatives (HW-08 nap interval, Codex package).
Protocol: ml/c2/BENCHMARK.md section "Candidate C3E" (hash in ml/reports/c3e_protocol_declared.json).

  python ml/c2/c3e.py oof <i>    CV worker for config i (0..11), resumable per fold
  python ml/c2/c3e.py select     choose config + point R2 from out-of-fold predictions (train data only)
  python ml/c2/c3e.py devval     final fit; development validation ONCE; credibility test
  python ml/c2/c3e.py freeze     (only if credible) freeze model hash + rule
  python ml/c2/c3e.py holdout    (only if frozen) score the reserved ambient holdout ONCE

Test split, final playlist and HW-07 outcomes are never read. No firmware source is written.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import re
import sys
import time

import numpy as np

ML = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ML))
sys.path.insert(0, str(ML / "c2"))
import c3d  # noqa: E402  (sets CAND=c3, imports select_c2 as c3d.S)
from test_model_parity_helper import prob as np_prob  # noqa: E402

S = c3d.S
AMB = pathlib.Path(r"C:\Users\John Paul\Documents\ChatGPT\JP\output\hw08_ambient_reuse")
OUT = ML / "data" / "c3e"
REP = ML / "reports"
H, ALPHA = 48, 1e-2
LEVEL_CONST = -14.0
CONFIGS = [(w, a, f) for w in (10, 40) for a in (0, 1, 4) for f in ("all72", "no64")]
CAPS = {"amb_per_hour": 2.0, "dev_fa_max": 2, "playback_fa": 0.025, "clean_fa": 0.015}
F_RANK = {"all72": 0, "no64": 1}


def cfg_name(c):
    return f"w{c[0]}_a{c[1]}_{c[2]}"


def inputs(X, f):
    X = np.array(X, dtype=np.float64, copy=True)
    if f == "no64":
        X[:, 64] = LEVEL_CONST
    return X


def ambient(name):
    if name == "reserved_ambient_holdout" and not (REP / "c3e_frozen.json").exists():
        raise SystemExit("reserved holdout may only be opened after C3E is frozen")
    d = np.load(AMB / f"{name}.npz", allow_pickle=False)
    o = np.argsort(d["window_id"], kind="stable")
    g = d["group"][o]
    blk = np.array([int(re.search(r"block_(\d+)$", s).group(1)) for s in g])
    return {"X": d["X"][o].astype(np.float64), "group": g, "block": blk, "fold": blk * 5 // 12}


def episodes(p, g, thr, k, n):
    tot = 0
    for b in dict.fromkeys(g.tolist()):
        q = p[g == b]
        on = np.convolve((q >= thr).astype(int), np.ones(n, int))[: len(q)] >= k
        tot += int(on[0]) + int((~on[:-1] & on[1:]).sum())
    return tot


def amb_metrics(p, g, thr, k, n):
    e = episodes(p, g, thr, k, n)
    h = len(p) * 1.024 / 3600
    return {"episodes": e, "hours": round(h, 4), "per_hour": e / h, "per_hour_ci95": poisson_ci(e, h)}


def poisson_ci(k, hours):
    lo = {0: 0.0, 1: 0.0253, 2: 0.242, 3: 0.619, 4: 1.09}.get(k)
    hi = {0: 3.689, 1: 5.572, 2: 7.225, 3: 8.767, 4: 10.24}.get(k)
    if lo is None:                                    # normal approximation beyond 4 events
        lo, hi = max(0.0, k - 1.96 * k ** 0.5), k + 1.96 * k ** 0.5
    return [round(lo / hours, 2), round(hi / hours, 2)]


def rows_for(Xs, ys, ms, dv, md, w, amb, ma, a, f):
    Xa, ya = [Xs[ms]], [ys[ms]]
    di = np.repeat(np.where(md & dv["keep"] & (dv["y"] >= 0))[0], w)
    Xa.append(dv["X"][di])
    ya.append(dv["y"][di])
    if a > 0:
        ai = np.repeat(np.where(ma)[0], a)
        Xa.append(amb["X"][ai])
        ya.append(np.zeros(len(ai), int))
    return inputs(np.concatenate(Xa), f), np.concatenate(ya)


def oof(i: int) -> int:
    w, a, f = CONFIGS[i]
    OUT.mkdir(parents=True, exist_ok=True)
    Xs, ys, rid, rend = c3d.sim("train")
    dv = c3d.device(c3d.T30)
    am = ambient("train")
    fold = np.array([rend[r]["fold"] for r in rid])
    bench = np.isin(np.array([rend[r]["kind"] for r in rid]), ["B0", "B1", "B2", "B3"])
    fn = OUT / f"oof_{cfg_name(CONFIGS[i])}.npz"
    if fn.exists():
        z = np.load(fn)
        ps, pd, pa = z["sim"], z["dev"], z["amb"]
    else:
        ps, pd, pa = (np.full(n, np.nan) for n in (len(ys), len(dv["y"]), len(am["X"])))
    t0 = time.time()
    for k in range(5):
        hs, hd, ha = (fold == k) & bench, dv["fold"] == k, am["fold"] == k
        if not (np.isnan(ps[hs]).any() or np.isnan(pd[hd]).any() or np.isnan(pa[ha]).any()):
            continue
        Xt, yt = rows_for(Xs, ys, (fold != k) & (ys >= 0), dv, dv["fold"] != k, w, am, am["fold"] != k, a, f)
        m, mean, scale = S.fit(Xt, yt, H, ALPHA)
        ps[hs] = S.predict(m, mean, scale, inputs(Xs[hs], f))
        pd[hd] = S.predict(m, mean, scale, inputs(dv["X"][hd], f))
        pa[ha] = S.predict(m, mean, scale, inputs(am["X"][ha], f))
        np.savez(fn, sim=ps, dev=pd, amb=pa)
        print(f"{cfg_name(CONFIGS[i])} fold {k}: {len(yt)} rows, {m.n_iter_} iters, {time.time() - t0:.0f}s", flush=True)
    return 0


def key(r):
    return (r["D30"]["recall"], -r["amb"]["episodes"], r["playback"]["recall"], -r["a"], -r["w"], -F_RANK[r["f"]],
            -c3d.RULE_RANK[(r["k"], r["n"])], r["thr"])


def ok(r, amb_max=CAPS["amb_per_hour"]):
    return (r["amb"]["per_hour"] <= amb_max + 1e-9 and r["D30"]["fp"] <= CAPS["dev_fa_max"]
            and r["playback"]["fa_rate"] <= CAPS["playback_fa"] and r["clean"]["fa_rate"] <= CAPS["clean_fa"])


def select() -> int:
    _, _, rid, rend = c3d.sim("train")
    bench = np.isin(np.array([rend[r]["kind"] for r in rid]), ["B0", "B1", "B2", "B3"])
    dv = c3d.device(c3d.T30)
    am = ambient("train")
    rows = []
    for c in CONFIGS:
        z = np.load(OUT / f"oof_{cfg_name(c)}.npz")
        assert not (np.isnan(z["sim"][bench]).any() or np.isnan(z["dev"]).any() or np.isnan(z["amb"]).any()), c
        ps, r_ = z["sim"][bench], rid[bench]
        for (k, n) in S.RULES:
            for thr in S.THRESHOLDS:
                rows.append({"w": c[0], "a": c[1], "f": c[2], "k": k, "n": n, "thr": thr,
                             "D30": c3d.dev_metrics(z["dev"], dv["trials"], thr, k, n),
                             "amb": amb_metrics(z["amb"], am["group"], thr, k, n),
                             "playback": S.rule_metrics(ps, r_, rend, S.PLAYBACK, thr, k, n),
                             "clean": S.rule_metrics(ps, r_, rend, ("B0",), thr, k, n)})
        print("scored", cfg_name(c), flush=True)
    feas = [r for r in rows if ok(r)]
    R2 = max(feas, key=key) if feas else None
    per_cfg = {cfg_name(c): max([r for r in feas if (r["w"], r["a"], r["f"]) == c], key=key, default=None) for c in CONFIGS}
    # unconstrained-by-ambient view per config (what C3D-style selection would pick), for the diagnosis
    per_cfg_noamb = {cfg_name(c): max([r for r in rows if (r["w"], r["a"], r["f"]) == c and ok(r, amb_max=1e9)],
                                      key=key, default=None) for c in CONFIGS}
    curve = []
    if R2 is not None:
        same = [r for r in rows if (r["w"], r["a"], r["f"]) == (R2["w"], R2["a"], R2["f"])]
        for lim in (0, 1, 2, 4, 8):
            c = [r for r in same if r["amb"]["per_hour"] <= lim + 1e-9 and r["D30"]["fp"] <= CAPS["dev_fa_max"]
                 and r["playback"]["fa_rate"] <= CAPS["playback_fa"] and r["clean"]["fa_rate"] <= CAPS["clean_fa"]]
            if c:
                b = max(c, key=key)
                curve.append({"amb_per_hour_max": lim, **{kk: b[kk] for kk in ("k", "n", "thr", "D30", "amb", "playback", "clean")}})
    out = {"protocol": "ml/c2/BENCHMARK.md 'Candidate C3E'", "caps": CAPS, "R2": R2, "n_feasible": len(feas),
           "per_config_best": per_cfg, "per_config_best_without_ambient_cap": per_cfg_noamb, "tradeoff_curve": curve}
    (REP / "c3e_selection.json").write_text(json.dumps(out, indent=1) + "\n")

    def brief(r):
        return None if r is None else (f'{r["k"]}/{r["n"]}@{r["thr"]}', round(r["D30"]["recall"], 3), r["D30"]["fp"],
                                       r["amb"]["episodes"], round(r["playback"]["recall"], 3),
                                       round(r["playback"]["fa_rate"], 4), round(r["clean"]["fa_rate"], 4))
    print("R2", R2 and cfg_name((R2["w"], R2["a"], R2["f"])), brief(R2))
    print("cols: rule, D30 recall, D30 FA, ambient episodes/60min, sim playback recall, sim playback FA, clean FA")
    for c in CONFIGS:
        print(f"  {cfg_name(c):18s} capped {brief(per_cfg[cfg_name(c)])}   no-amb-cap {brief(per_cfg_noamb[cfg_name(c)])}")
    print("curve", [(c["amb_per_hour_max"], f'{c["k"]}/{c["n"]}@{c["thr"]}', round(c["D30"]["recall"], 3), c["amb"]["episodes"]) for c in curve])
    return 0


def final_model(sel):
    w, a, f = sel["w"], sel["a"], sel["f"]
    Xs, ys, _, _ = c3d.sim("train")
    dv = c3d.device(c3d.T30)
    am = ambient("train")
    Xt, yt = rows_for(Xs, ys, ys >= 0, dv, np.ones(len(dv["y"]), bool), w, am, np.ones(len(am["X"]), bool), a, f)
    m, mean, scale = S.fit(Xt, yt, H, ALPHA)
    W1 = m.coefs_[0].T.astype(np.float32)
    em, es = mean.copy(), scale.copy()               # exported copies; (mean, scale) stay valid for m
    if f == "no64":                                  # constant input -> exact zero weight column (scale fixed to 1)
        W1[:, 64] = 0.0
        em[64], es[64] = 0.0, 1.0
    p = {"mean": em.astype(np.float32).tolist(), "scale": es.astype(np.float32).tolist(), "W1": W1.tolist(),
         "b1": m.intercepts_[0].astype(np.float32).tolist(), "w2": m.coefs_[1][:, 0].astype(np.float32).tolist(),
         "b2": float(m.intercepts_[1][0]), "hidden": H, "alpha": ALPHA, "device_weight": w, "ambient_repeat": a,
         "inputs": f, "feature_version": "BMFEAT2", "pipeline": "C3E", "training_rows": int(len(yt)),
         "threshold": sel["thr"], "confirm_k": sel["k"], "confirm_n": sel["n"]}
    p["model_id"] = "cry-c3e-" + hashlib.sha256(json.dumps(p, sort_keys=True).encode()).hexdigest()[:10]
    return p, m, mean, scale


def devval() -> int:
    path = REP / "c3e_devval.json"
    if path.exists():
        print("c3e_devval.json exists: development validation is scored ONCE; refusing")
        return 2
    sel = json.loads((REP / "c3e_selection.json").read_text())["R2"]
    if sel is None:
        print("no feasible R2 point in CV: C3E not credible; nothing validated")
        return 2
    P, m, mean, scale = final_model(sel)
    f, thr, k, n = sel["f"], sel["thr"], sel["k"], sel["n"]
    # parity: exported params == sklearn model on the same inputs
    ad = ambient("development_validation")
    ref = S.predict(m, mean, scale, inputs(ad["X"], f))      # sklearn model on its own training inputs
    pdv = np_prob(P, ad["X"])                                  # exported params on RAW BMFEAT2 windows (as firmware)
    rep_parity = float(np.max(np.abs(ref - pdv)))
    assert rep_parity < 1e-4, rep_parity
    rep = {"note": "C3E development validation, scored ONCE; reserved holdout NOT opened; v30f is USED (second use, "
                   "comparative only); sim validation third use", "model_id": P["model_id"],
           "config": {"w_dev": sel["w"], "ambient_repeat": sel["a"], "inputs": f}, "rule": {"threshold": thr, "k": k, "n": n},
           "cv": {kk: sel[kk] for kk in ("D30", "amb", "playback", "clean")}}
    rep["ambient_dev"] = amb_metrics(pdv, ad["group"], thr, k, n)
    rep["ambient_dev"]["frac_p_ge_thr"] = round(float((pdv >= thr).mean()), 4)
    at = ambient("train")
    rep["ambient_train_in_sample_info"] = amb_metrics(np_prob(P, at["X"]), at["group"], thr, k, n)
    dv = c3d.device(c3d.V30)
    pv = np_prob(P, dv["X"])
    d = c3d.dev_metrics(pv, dv["trials"], thr, k, n)
    d["recall_ci95"] = c3d.wilson(d["tp"], d["tp"] + d["fn"])
    d["missed"] = [t["clip"] for t in dv["trials"] if t["cry"] and not S.fires(pv[t["start"]:t["end"]], thr, k, n)]
    d["false_alarm_trials"] = [t["clip"] for t in dv["trials"] if not t["cry"] and S.fires(pv[t["start"]:t["end"]], thr, k, n)]
    d["silence_max_p"] = [round(float(pv[t["start"]:t["end"]].max()), 3) for t in dv["trials"] if t["clip"].startswith("silence:")]
    rep["v30f_USED"] = d
    rep["v30f_c3d_reference"] = {"recall": "8/15", "false_alarms": "1/25"}
    Xv, _, rv, rendv = c3d.sim("val")
    pc = np_prob(P, Xv)
    base = json.loads((ML / "models" / "model.json").read_text())
    Xb = np.load(ML / "data" / "c2" / "val.npz")
    ob = np.argsort(Xb["rid"], kind="stable")
    assert np.array_equal(Xb["rid"][ob], rv)
    pb = np_prob(base, Xb["X"][ob])
    kinds = {"B0": ("B0",), "playback_B1_B3": S.PLAYBACK}
    rep["sim_val"] = {nm: S.rule_metrics(pc, rv, rendv, kk, thr, k, n) for nm, kk in kinds.items()}
    rep["sim_val_baseline"] = {nm: S.rule_metrics(pb, rv, rendv, kk, base["threshold"], 2, 3) for nm, kk in kinds.items()}
    b = rep["sim_val_baseline"]
    c = {"a_ambient_dev_le_1_episode": rep["ambient_dev"]["episodes"] <= 1,
         "b_v30f_recall_ge_8of15_and_cv_D30_ge_0.70": d["tp"] >= 8 and sel["D30"]["recall"] >= 0.70,
         "c_v30f_fa_le_2of25": d["fp"] <= 2,
         "d_sim_fa_and_clean_precision_vs_baseline": (rep["sim_val"]["playback_B1_B3"]["fa_rate"] <= b["playback_B1_B3"]["fa_rate"]
                                                      and rep["sim_val"]["B0"]["precision"] >= b["B0"]["precision"] - 0.02)}
    c["credible"] = all(c.values())
    rep["credibility"] = c
    path.write_text(json.dumps(rep, indent=1) + "\n")
    (ML / "c2" / "model_c3e.json").write_text(json.dumps(P) + "\n")
    show = lambda mm: {kk: (round(v, 3) if isinstance(v, float) else v) for kk, v in mm.items() if not isinstance(v, list) or kk.endswith("ci95")}  # noqa: E731
    print("model", P["model_id"], rep["config"], rep["rule"])
    print("ambient dev", rep["ambient_dev"])
    print("ambient train in-sample", rep["ambient_train_in_sample_info"])
    print("v30f (USED)", show(d), "missed", len(d["missed"]), "FA", d["false_alarm_trials"], "silence max p", d["silence_max_p"])
    print("sim val", {kk: show(v) for kk, v in rep["sim_val"].items()})
    print("baseline", {kk: show(v) for kk, v in b.items()})
    print("credibility", c)
    return 0


def freeze() -> int:
    dv = json.loads((REP / "c3e_devval.json").read_text())
    if not dv["credibility"]["credible"]:
        print("not credible: no freeze, holdout stays unopened")
        return 2
    if (REP / "c3e_frozen.json").exists():
        print("already frozen")
        return 2
    raw = (ML / "c2" / "model_c3e.json").read_bytes()
    P = json.loads(raw)
    fr = {"model_id": P["model_id"], "model_json_sha256": hashlib.sha256(raw).hexdigest(),
          "rule": {"threshold": P["threshold"], "k": P["confirm_k"], "n": P["confirm_n"]},
          "holdout_rule": "alarm episodes (rising edges of k-of-n state per contiguous block); pass if <= 1 in 19.4 min",
          "frozen_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
          "holdout_report_existed": (REP / "c3e_holdout.json").exists()}
    (REP / "c3e_frozen.json").write_text(json.dumps(fr, indent=1) + "\n")
    print(fr)
    return 0


def holdout() -> int:
    fr = json.loads((REP / "c3e_frozen.json").read_text())
    if (REP / "c3e_holdout.json").exists():
        print("holdout already scored ONCE; refusing")
        return 2
    raw = (ML / "c2" / "model_c3e.json").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == fr["model_json_sha256"], "model changed after freeze"
    P = json.loads(raw)
    h = ambient("reserved_ambient_holdout")
    p = np_prob(P, h["X"])
    r = fr["rule"]
    m = amb_metrics(p, h["group"], r["threshold"], r["k"], r["n"])
    m["frac_p_ge_thr"] = round(float((p >= r["threshold"]).mean()), 4)
    out = {"model_id": P["model_id"], "rule": r, "holdout": m, "passes_predeclared": m["episodes"] <= 1,
           "note": "reserved ambient holdout scored ONCE after freeze; one room/night; aggregate [64] stats were "
                   "inspected by Codex before splitting"}
    (REP / "c3e_holdout.json").write_text(json.dumps(out, indent=1) + "\n")
    print(out)
    return 0


if __name__ == "__main__":
    cmd = sys.argv[1]
    sys.exit({"oof": lambda: oof(int(sys.argv[2])), "select": select, "devval": devval, "freeze": freeze,
              "holdout": holdout}[cmd]())
