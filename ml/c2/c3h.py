"""Candidate C3H = C3F with ONE change: 3 board cry windows whose source audio has no cry content under ANY admissible
playback alignment are EXCLUDED from training (keep = False; not relabelled negative). List fixed in
ml/reports/c3h_label_exclusions.json, from the training-only audit ml/diag/label_audit_device.py
(ml/reports/label_audit_device.json). Faint or partly-pause windows that contain cry content stay positive.
Protocol: ml/c2/BENCHMARK.md section "Candidate C3H" (hash in ml/reports/c3h_protocol_declared.json).
Generated from ml/c2/c3f.py by text substitution (c3f -> c3h); only this docstring and train_device() differ.

  python ml/c2/c3h.py oof        CV worker (one fixed config), resumable per fold        -> ml/data/c3h/oof.npz
  python ml/c2/c3h.py select     rule point R3 from out-of-fold predictions (training data only)
  python ml/c2/c3h.py freeze     final fit on all training data; freeze model hash + rule BEFORE any validation
  python ml/c2/c3h.py validate   score ONCE: HW-09 val cries + 4 ambient non-cry trials, reserved ambient holdout (first opening),
                                 ambient development (2nd use), sim val; paired comparators C3D/C3E; acceptance a-f

Never read: test split, final playlist, HW-07 outcomes, v30f (spent). C3D/C3E records are not changed (their models
are only re-used as fixed paired comparators on the new validation trials). No firmware source, upload or reset.
"""
from __future__ import annotations

import glob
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
from test_model_parity_helper import prob as np_prob  # noqa: E402

S = c3d.S
OUT = ML / "data" / "c3h"
REP = ML / "reports"
DEV = ML / "data" / "device"
W, A, F = 40, 1, "no64"                       # fixed configuration (no config search)
H, ALPHA = c3e.H, c3e.ALPHA
CAPS = dict(c3e.CAPS)                         # amb <= 2/h, device non-cry FA <= 2, sim playback FA <= 2.5 %, clean <= 1.5 %
TRAIN_BLOCKS = ("h9t30", "h9t36")             # HW-09 session suffixes (capture_training --session <S>h9t30 ...)
VAL_BLOCKS = ("h9v30", "h9v36")
ACCEPT = {"cv_recall_min": 0.70, "val_tp_min": 13, "val_n": 20, "per_distance_tp_min": 5,
          "holdout_episodes_max": 1, "amb_dev_episodes_max": 1, "val_ambient_fires_max": 0}


def session_file(suffix: str) -> pathlib.Path:
    hits = sorted(glob.glob(str(DEV / f"*{suffix}" / "features.npz")))
    if len(hits) != 1:
        raise SystemExit(f"expected exactly one device session *{suffix}, found {len(hits)}")
    return pathlib.Path(hits[0])


def trial_conditions(path) -> dict:
    """Operator flags recorded at capture time (HW-09 capture_training --flag-conditions): clip -> [condition, note].
    Metadata only (amendment 1): flags never remove, relabel, reweight or replace a trial."""
    a = np.load(path, allow_pickle=False)
    return json.loads(str(a["trial_conditions"])) if "trial_conditions" in a.files else {}


def by_condition(hits, trials):
    out = {}
    for h, t in zip(hits, trials):
        c = out.setdefault(t["condition"], {"tp": 0, "n": 0})
        c["tp"] += int(h)
        c["n"] += 1
    return out


def device_multi(paths, infer_keep):
    """Concatenate c3d.device() of several sessions; trial start/end shifted. infer_keep[i]: sessions captured with
    the live containment rule (no 'keep' array) use keep = (y >= 0) (cry windows outside playback are y = -1)."""
    X, y, keep, fold, trials, src = [], [], [], [], [], []
    off = 0
    for i, p in enumerate(paths):
        d = c3d.device(p)
        cond = trial_conditions(p)
        k = (d["y"] >= 0) if infer_keep[i] else d["keep"]
        X.append(d["X"]); y.append(d["y"]); keep.append(k); fold.append(d["fold"])
        for t in d["trials"]:
            trials.append(dict(t, start=t["start"] + off, end=t["end"] + off, session=pathlib.Path(p).parent.name,
                               condition=cond.get(t["clip"], ["unflagged", ""])[0]))
        src.append(pathlib.Path(p).parent.name)
        off += len(d["y"])
    return {"X": np.concatenate(X), "y": np.concatenate(y), "keep": np.concatenate(keep).astype(bool),
            "fold": np.concatenate(fold), "trials": trials, "sessions": src}


EXCLUSIONS = REP / "c3h_label_exclusions.json"


def window_ids(path):
    """(session, clip, window) per row in c3d.device() order (clip capture order, then window index)."""
    a = np.load(path, allow_pickle=True)
    out = []
    for c in dict.fromkeys(a["clip"].tolist()):
        idx = np.where(a["clip"] == c)[0]
        idx = idx[np.argsort(a["window"][idx], kind="stable")]
        out += [(pathlib.Path(path).parent.name, c, int(w)) for w in a["window"][idx]]
    return out


def apply_exclusions(dv, paths, excluded):
    ids = [i for p in paths for i in window_ids(p)]
    assert len(ids) == len(dv["y"])
    want = {(e["session"], e["clip"], int(e["window"])) for e in excluded}
    hit = np.array([i in want for i in ids])
    assert hit.sum() == len(want), "every declared exclusion must match exactly one training window"
    assert (dv["y"][hit] == 1).all() and dv["keep"][hit].all(), "exclusions must be kept positive windows"
    dv = dict(dv, keep=dv["keep"] & ~hit)
    dv["excluded_rows"] = np.where(hit)[0]
    return dv


def train_device():
    paths = [c3d.T30] + [session_file(s) for s in TRAIN_BLOCKS]
    dv = device_multi(paths, [False, True, True])
    return apply_exclusions(dv, paths, json.loads(EXCLUSIONS.read_text())["excluded"])


def val_device():
    return device_multi([session_file(s) for s in VAL_BLOCKS], [True, True])


def oof() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    Xs, ys, rid, rend = c3d.sim("train")
    dv = train_device()
    am = c3e.ambient("train")
    fold = np.array([rend[r]["fold"] for r in rid])
    bench = np.isin(np.array([rend[r]["kind"] for r in rid]), ["B0", "B1", "B2", "B3"])
    fn = OUT / "oof.npz"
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
        Xt, yt = c3e.rows_for(Xs, ys, (fold != k) & (ys >= 0), dv, dv["fold"] != k, W, am, am["fold"] != k, A, F)
        m, mean, scale = S.fit(Xt, yt, H, ALPHA)
        ps[hs] = S.predict(m, mean, scale, c3e.inputs(Xs[hs], F))
        pd[hd] = S.predict(m, mean, scale, c3e.inputs(dv["X"][hd], F))
        pa[ha] = S.predict(m, mean, scale, c3e.inputs(am["X"][ha], F))
        np.savez(fn, sim=ps, dev=pd, amb=pa)
        print(f"c3h fold {k}: {len(yt)} rows, {m.n_iter_} iters, {time.time() - t0:.0f}s", flush=True)
    return 0


def key(r):
    return (r["D"]["recall"], -r["amb"]["episodes"], r["playback"]["recall"], -c3d.RULE_RANK[(r["k"], r["n"])], r["thr"])


def feasible(r):
    return (r["amb"]["per_hour"] <= CAPS["amb_per_hour"] + 1e-9 and r["D"]["fp"] <= CAPS["dev_fa_max"]
            and r["playback"]["fa_rate"] <= CAPS["playback_fa"] and r["clean"]["fa_rate"] <= CAPS["clean_fa"])


def select() -> int:
    _, _, rid, rend = c3d.sim("train")
    bench = np.isin(np.array([rend[r]["kind"] for r in rid]), ["B0", "B1", "B2", "B3"])
    dv = train_device()
    am = c3e.ambient("train")
    z = np.load(OUT / "oof.npz")
    assert not (np.isnan(z["sim"][bench]).any() or np.isnan(z["dev"]).any() or np.isnan(z["amb"]).any())
    ps, r_ = z["sim"][bench], rid[bench]
    rows = []
    for (k, n) in S.RULES:
        for thr in S.THRESHOLDS:
            rows.append({"k": k, "n": n, "thr": thr, "D": c3d.dev_metrics(z["dev"], dv["trials"], thr, k, n),
                         "amb": c3e.amb_metrics(z["amb"], am["group"], thr, k, n),
                         "playback": S.rule_metrics(ps, r_, rend, S.PLAYBACK, thr, k, n),
                         "clean": S.rule_metrics(ps, r_, rend, ("B0",), thr, k, n)})
    feas = [r for r in rows if feasible(r)]
    R3 = max(feas, key=key) if feas else None
    if R3 is not None:                                        # descriptive breakdown of the chosen point
        R3["D_by_session"] = {s: c3d.dev_metrics(z["dev"], dv["trials"], R3["thr"], R3["k"], R3["n"],
                                                 select=lambda t, s=s: t["session"] == s) for s in dv["sessions"]}
        R3["D_by_condition"] = by_condition(
            [bool(S.fires(z["dev"][t["start"]:t["end"]], R3["thr"], R3["k"], R3["n"])) for t in dv["trials"] if t["cry"]],
            [t for t in dv["trials"] if t["cry"]])
        R3["D_by_source"] = {s: c3d.dev_metrics(z["dev"], dv["trials"], R3["thr"], R3["k"], R3["n"],
                                                select=lambda t, s=s: t["group"].startswith(s + ":")) for s in ("dac", "esc50")}
    out = {"protocol": "ml/c2/BENCHMARK.md 'Candidate C3H'", "config": {"w_dev": W, "ambient_repeat": A, "inputs": F},
           "caps": CAPS, "R3": R3, "n_feasible": len(feas),
           "cv_ok": R3 is not None and R3["D"]["recall"] >= ACCEPT["cv_recall_min"]}
    (REP / "c3h_selection.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: out[k] for k in ("n_feasible", "cv_ok")}),
          R3 and {kk: R3[kk] for kk in ("k", "n", "thr", "D", "amb")})
    return 0


def final_model(sel):
    Xs, ys, _, _ = c3d.sim("train")
    dv = train_device()
    am = c3e.ambient("train")
    Xt, yt = c3e.rows_for(Xs, ys, ys >= 0, dv, np.ones(len(dv["y"]), bool), W, am, np.ones(len(am["X"]), bool), A, F)
    m, mean, scale = S.fit(Xt, yt, H, ALPHA)
    W1 = m.coefs_[0].T.astype(np.float32)
    em, es = mean.copy(), scale.copy()
    W1[:, 64] = 0.0                                    # no64: constant input -> exact zero weight column
    em[64], es[64] = 0.0, 1.0
    p = {"mean": em.astype(np.float32).tolist(), "scale": es.astype(np.float32).tolist(), "W1": W1.tolist(),
         "b1": m.intercepts_[0].astype(np.float32).tolist(), "w2": m.coefs_[1][:, 0].astype(np.float32).tolist(),
         "b2": float(m.intercepts_[1][0]), "hidden": H, "alpha": ALPHA, "device_weight": W, "ambient_repeat": A,
         "inputs": F, "feature_version": "BMFEAT2", "pipeline": "C3H", "training_rows": int(len(yt)),
         "device_sessions": dv["sessions"], "threshold": sel["thr"], "confirm_k": sel["k"], "confirm_n": sel["n"]}
    p["model_id"] = "cry-c3h-" + hashlib.sha256(json.dumps(p, sort_keys=True).encode()).hexdigest()[:10]
    return p, m, mean, scale, Xt


def freeze() -> int:
    if (REP / "c3h_frozen.json").exists():
        print("already frozen; refusing")
        return 2
    sel = json.loads((REP / "c3h_selection.json").read_text())
    if not sel["cv_ok"]:
        print("no feasible CV point with recall >= 0.70: C3H not credible; nothing frozen, nothing validated")
        return 2
    P, m, mean, scale, Xt = final_model(sel["R3"])
    probe = Xt[:2000]                                  # parity on training inputs (no validation data touched)
    parity = float(np.max(np.abs(S.predict(m, mean, scale, probe) - np_prob(P, probe))))
    assert parity < 1e-4, parity
    raw = (json.dumps(P) + "\n").encode()
    (ML / "c2" / "model_c3h.json").write_bytes(raw)
    fr = {"model_id": P["model_id"], "model_json_sha256": hashlib.sha256(raw).hexdigest(),
          "rule": {"threshold": P["threshold"], "k": P["confirm_k"], "n": P["confirm_n"]}, "parity_max_abs": parity,
          "acceptance": ACCEPT, "frozen_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
          "validation_report_existed": (REP / "c3h_validation.json").exists()}
    (REP / "c3h_frozen.json").write_text(json.dumps(fr, indent=1) + "\n")
    print(fr)
    return 0


def comparator(name):
    """Fixed earlier models with their recorded rules: C3D's rule lives in c3d_selection.json 'R' (model JSON has no
    rule fields); C3E's in its model JSON. Both 3-of-5 @ 0.90 as recorded."""
    P = json.loads((ML / "c2" / f"model_{name}.json").read_text())
    if name == "c3d":
        R = json.loads((REP / "c3d_selection.json").read_text())["R"]
        return P, (R["thr"], R["k"], R["n"])
    return P, (P["threshold"], P["confirm_k"], P["confirm_n"])


def trial_hits(p, trials, rule):
    thr, k, n = rule
    return [bool(S.fires(p[t["start"]:t["end"]], thr, k, n)) for t in trials]


def acceptance(cv_recall, val_tp, val_n, tp_by_dist, comp_tp, holdout_ep, amb_dev_ep, amb_fires, sim_ok, parity):
    """Pure function of the declared criteria (unit-tested with synthetic numbers)."""
    c = {"a_cv_recall_ge_0.70": cv_recall >= ACCEPT["cv_recall_min"],
         "b_val_recall_ge_13of20_and_each_distance_ge_5of10": val_n == ACCEPT["val_n"] and val_tp >= ACCEPT["val_tp_min"]
         and all(v >= ACCEPT["per_distance_tp_min"] for v in tp_by_dist.values()),
         "c_not_below_either_comparator_on_same_trials": all(val_tp >= v for v in comp_tp.values()),
         "d_room_noise_incl_4_ambient_trials": holdout_ep <= ACCEPT["holdout_episodes_max"] and amb_dev_ep <= ACCEPT["amb_dev_episodes_max"]
         and amb_fires <= ACCEPT["val_ambient_fires_max"],
         "e_sim_val_vs_baseline": bool(sim_ok),
         "f_parity_lt_1e-4": parity < 1e-4}
    c["credible"] = all(c.values())
    return c


def validate() -> int:
    path = REP / "c3h_validation.json"
    if path.exists():
        print("c3h_validation.json exists: validation is scored ONCE; refusing")
        return 2
    fr = json.loads((REP / "c3h_frozen.json").read_text())
    raw = (ML / "c2" / "model_c3h.json").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == fr["model_json_sha256"], "model changed after freeze"
    P = json.loads(raw)
    r = fr["rule"]
    rule = (r["threshold"], r["k"], r["n"])
    sel = json.loads((REP / "c3h_selection.json").read_text())["R3"]
    vd = val_device()
    cry_t = [t for t in vd["trials"] if t["cry"]]
    amb_t = [t for t in vd["trials"] if not t["cry"]]          # the 4 no-playback AMBIENT non-cry trials
    pv = np_prob(P, vd["X"])
    hits = trial_hits(pv, cry_t, rule)
    tp = int(sum(hits))
    by_dist = {s: int(sum(h for h, t in zip(hits, cry_t) if t["session"] == s)) for s in vd["sessions"]}
    n_by_dist = {s: sum(t["session"] == s for t in cry_t) for s in vd["sessions"]}
    amb_hits = trial_hits(pv, amb_t, rule)
    amb_fires = int(sum(amb_hits))
    comps = {}
    for nm in ("c3d", "c3e"):
        Pc, rc = comparator(nm)
        hc = trial_hits(np_prob(Pc, vd["X"]), cry_t, rc)
        comps[nm] = {"tp": int(sum(hc)), "rule": rc, "c3h_only": int(sum(a and not b for a, b in zip(hits, hc))),
                     "comparator_only": int(sum(b and not a for a, b in zip(hits, hc)))}
    ho = _holdout()
    ph = np_prob(P, ho["X"])
    hm = c3e.amb_metrics(ph, ho["group"], *rule)
    ad = c3e.ambient("development_validation")
    dm = c3e.amb_metrics(np_prob(P, ad["X"]), ad["group"], *rule)
    Xv, _, rv, rendv = c3d.sim("val")
    pc = np_prob(P, Xv)
    base = json.loads((ML / "models" / "model.json").read_text())
    Xb = np.load(ML / "data" / "c2" / "val.npz")
    ob = np.argsort(Xb["rid"], kind="stable")
    assert np.array_equal(Xb["rid"][ob], rv)
    pb = np_prob(base, Xb["X"][ob])
    kinds = {"B0": ("B0",), "playback_B1_B3": S.PLAYBACK}
    sv = {nm: S.rule_metrics(pc, rv, rendv, kk, *rule) for nm, kk in kinds.items()}
    sb = {nm: S.rule_metrics(pb, rv, rendv, kk, base["threshold"], 2, 3) for nm, kk in kinds.items()}
    sim_ok = sv["playback_B1_B3"]["fa_rate"] <= sb["playback_B1_B3"]["fa_rate"] and sv["B0"]["precision"] >= sb["B0"]["precision"] - 0.02
    acc = acceptance(sel["D"]["recall"], tp, len(cry_t), by_dist, {k: v["tp"] for k, v in comps.items()},
                     hm["episodes"], dm["episodes"], amb_fires, sim_ok, fr["parity_max_abs"])
    rep = {"note": "C3H validation, scored ONCE after freeze. HW-09 val cries + ambient trials first use (operator flags are descriptive only); reserved ambient "
                   "holdout first opening; ambient development 2nd use; sim val repeated use; C3D/C3E = fixed paired "
                   "comparators only (their records unchanged)", "model_id": P["model_id"], "rule": r,
           "val_cry": {"tp": tp, "n": len(cry_t), "recall": tp / len(cry_t) if cry_t else 0.0,
                       "recall_ci95": c3d.wilson(tp, len(cry_t)), "tp_by_session": by_dist, "n_by_session": n_by_dist,
                       "missed": [t["clip"] for h, t in zip(hits, cry_t) if not h],
                       "by_operator_flag_descriptive": by_condition(hits, cry_t)},
           "val_ambient_trials": {"n": len(amb_t), "fires": amb_fires,
                                  "trials": [{"clip": t["clip"], "fired": h, "max_p": round(float(pv[t["start"]:t["end"]].max()), 3),
                                              "conditions": trial_conditions(session_file(t["session"][-5:])).get(t["clip"])}
                                             for h, t in zip(amb_hits, amb_t)]},
           "comparators_paired": comps, "reserved_ambient_holdout": hm, "ambient_development_2nd_use": dm,
           "sim_val": sv, "sim_val_baseline": sb, "acceptance": acc}
    path.write_text(json.dumps(rep, indent=1) + "\n")
    print(json.dumps({k: rep[k] for k in ("val_cry", "val_ambient_trials", "comparators_paired", "acceptance")}, indent=1))
    print("holdout", hm, "ambient dev", dm)
    return 0


def _holdout():
    """Reserved ambient holdout (first opening). c3e.ambient() refuses it unless c3e_frozen.json exists (C3E never
    froze), so C3H loads it here, only from validate(), only after c3h_frozen.json exists."""
    if not (REP / "c3h_frozen.json").exists():
        raise SystemExit("reserved holdout may only be opened after C3H is frozen")
    import re
    d = np.load(c3e.AMB / "reserved_ambient_holdout.npz", allow_pickle=False)
    o = np.argsort(d["window_id"], kind="stable")
    g = d["group"][o]
    blk = np.array([int(re.search(r"block_(\d+)$", s).group(1)) for s in g])
    return {"X": d["X"][o].astype(np.float64), "group": g, "block": blk}


if __name__ == "__main__":
    sys.exit({"oof": oof, "select": select, "freeze": freeze, "validate": validate}[sys.argv[1]]())
