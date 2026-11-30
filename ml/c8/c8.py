"""C8: clip-level scorer vs the unweighted strongest window (development only). Protocol: ml/c8/PROTOCOL.md.

  python -B ml/c8/c8.py screen      ONCE -> ml/reports/c8_results.json (cached development inputs only, no audio)
"""
from __future__ import annotations

import json
import pathlib
import sys

sys.dont_write_bytecode = True
import numpy as np  # noqa: E402

ML = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ML / "c7"))
import c7  # noqa: E402  (fold_of, dev_rows, fit_lr, cut_for, gates, limits; also loads c6 and Codex's screen as cs)

c6, cs, CONDS = c7.c6, c7.cs, c7.CONDS
REP = ML / "reports"
RESULTS, DECLARED = REP / "c8_results.json", REP / "c8_protocol_declared.json"
REG = 0.1
CTX = tuple(range(64, 72))            # BMFEAT1 log-energy mean/std, high/low voiced, harmonicity, flux, centroid, active
DIFF = (64, 66, 68)                   # log-energy mean, high voiced, harmonicity
INPUTS = ("strongest", "best_neighbour", "mean_others", "log_energy", "log_energy_std", "voiced_high", "voiced_low",
          "harmonicity", "flux", "centroid", "active", "d_log_energy", "d_voiced_high", "d_harmonicity")
NEIGHBOURS = {0: (1,), 1: (0, 2), 2: (1,)}


def clip_inputs(p, X):
    """p (..., 3) window probabilities, X (..., 3, 72) features -> (..., 14) clip inputs."""
    L, shape = c6.logit(p, 1e-6).reshape(-1, 3), p.shape[:-1]
    X = np.asarray(X, float).reshape(-1, 3, 72)
    out = np.empty((len(L), len(INPUTS)))
    for i, (w, f) in enumerate(zip(L, X)):
        m = int(np.argmax(w))
        near, others = list(NEIGHBOURS[m]), [j for j in range(3) if j != m]
        out[i] = np.r_[w[m], w[near].max(), w[others].mean(), f[m, list(CTX)],
                       f[m, list(DIFF)] - f[near][:, list(DIFF)].mean(axis=0)]
    return out.reshape(*shape, len(INPUTS))


def window_probs(inputs, y, fit, score):
    """Unweighted context window model; NaN for rows that were not scored."""
    out = np.full(inputs.shape[:3], np.nan)
    out[score] = cs.fit_context(inputs, y, np.zeros(len(y), bool), fit, score, 1.0)
    return out


def score_clips(inputs, y, folds, fit_folds, score):
    """Fit both stages on fit_folds only. Returns (window probabilities, candidate clip scores, clip model)."""
    fit = np.isin(folds, fit_folds)
    assert not (fit & score).any()
    X = inputs[..., 1:]
    inner = np.full(inputs.shape[:3], np.nan)
    for j in fit_folds:
        held = folds == j
        inner[held] = window_probs(inputs, y, fit & ~held, held)[held]
    assert np.isfinite(inner[fit]).all() and np.isnan(inner[~fit]).all()
    m = c7.fit_lr(clip_inputs(inner[fit], X[fit]).reshape(-1, len(INPUTS)), np.repeat(y[fit], 2).astype(int), REG)
    p = window_probs(inputs, y, fit, score)
    clip = np.full(inputs.shape[:2], np.nan)
    clip[score] = c6.combo_prob(m, clip_inputs(p[score], X[score]))
    return p, clip, m


def improves(cand, ref):
    g = c7.gates(cand)
    kept = g["clean_recall"] and g["clean_false_alerts"] and g["quiet_false_alerts"]
    return bool(kept and cand["quiet"]["tp"] > ref["quiet"]["tp"])


def changes(a, b):
    a, b = np.asarray(a, bool), np.asarray(b, bool)
    return {"only_candidate": int((a & ~b).sum()), "only_reference": int((~a & b).sum())}


def screen():
    if RESULTS.exists():
        raise SystemExit("c8_results.json exists: the screen is run ONCE")
    for rel, h in json.loads(DECLARED.read_text())["file_sha256"].items():
        assert c6.sha(ML.parent / rel) == h, f"{rel} changed after declaration"
    R = c7.dev_rows()
    _, inputs, y, _, folds = cs.load_dev(ML.parent)
    assert (y == [r["cry"] for r in R]).all() and (folds == [c7.fold_of(r["group"]) for r in R]).all()

    alert = {a: np.zeros((len(R), 2), bool) for a in ("reference", "candidate")}
    thr, coefs, strongest = {a: [] for a in alert}, [], np.full((len(R), 2), np.nan)
    for k in range(5):
        test, cal = folds == k, folds == (k + 1) % 5
        fit_folds = [f for f in range(5) if f not in (k, (k + 1) % 5)]
        p, clip, m = score_clips(inputs, y, folds, fit_folds, test | cal)
        scores = {"reference": p.max(axis=-1), "candidate": clip}
        strongest[test] = scores["reference"][test]
        coefs.append(m["coef"])
        for a, s in scores.items():
            t = c7.cut_for(s[cal], y[cal])
            alert[a][test] = s[test] >= t
            thr[a].append(t)

    old = json.loads((REP / "c7_results.json").read_text())
    for i, (r, o) in enumerate(zip(R, old["alerts"], strict=True)):
        assert r["group"] == o["group"], "STOP: row order differs from C7"
        assert [bool(v) for v in alert["reference"][i]] == [o[f"strongest_unweighted_{c}"] for c in CONDS], \
            "STOP: C7 strongest_unweighted alerts not reproduced"
    assert np.allclose(thr["reference"], old["thresholds_by_fold"]["strongest_unweighted"], rtol=0, atol=1e-9), \
        "STOP: C7 thresholds not reproduced"

    T = {a: c6.tally({c: v[:, j] for j, c in enumerate(CONDS)}, R) for a, v in alert.items()}
    G = {a: c7.gates(t) for a, t in T.items()}
    better = improves(T["candidate"], T["reference"])
    near = (strongest[:, 1] >= 0.5) & ~alert["reference"][:, 1]
    K = np.array(coefs)
    by_fold = {a: {c: {"tp": [int(v[(folds == k) & y, j].sum()) for k in range(5)],
                       "fp": [int(v[(folds == k) & ~y, j].sum()) for k in range(5)]}
                   for j, c in enumerate(CONDS)} for a, v in alert.items()}
    out = {"n_groups": len(R), "limits": c7.limits(int(y.sum()), int((~y).sum())), "arms": T, "gates": G,
           "candidate_improves_within_limits": better, "candidate_advances": bool(better and all(G["candidate"].values())),
           "reference_reproduced": True, "thresholds_by_fold": thr, "counts_by_fold": by_fold,
           "fold_sizes": [[int(((folds == k) & y).sum()), int(((folds == k) & ~y).sum())] for k in range(5)],
           "paired": {f"{c}_{n}": changes(alert["candidate"][mask, j], alert["reference"][mask, j])
                      for j, c in enumerate(CONDS) for n, mask in (("cries", y), ("false_alerts", ~y))},
           "target_subset": {"quiet_misses_with_window_p_ge_0.5": int((near & y).sum()),
                             "found_by_candidate": int((near & y & alert["candidate"][:, 1]).sum()),
                             "all_reference_quiet_misses": int((y & ~alert["reference"][:, 1]).sum()),
                             "noncry_quiet_with_window_p_ge_0.5_no_alert": int((near & ~y).sum()),
                             "of_those_candidate_false_alerts": int((near & ~y & alert["candidate"][:, 1]).sum())},
           "coefficients": {n: {"mean": float(K[:, i].mean()), "by_fold": K[:, i].tolist()} for i, n in enumerate(INPUTS)},
           "alerts": [dict(group=r["group"], clip=r["clip"], category=r["category"], fold=int(folds[i]),
                           **{f"{a}_{c}": bool(v[i, j]) for a, v in alert.items() for j, c in enumerate(CONDS)})
                      for i, r in enumerate(R)]}
    RESULTS.write_text(json.dumps(out, indent=1) + "\n")
    for a, t in T.items():
        print(f"{a:10s}", {c: f"cries {t[c]['tp']}/{t[c]['cries']} {t[c]['recall_ci95']}, false {t[c]['fp']}/{t[c]['noncry']} "
                              f"{t[c]['fa_ci95']} {t[c]['fp_categories']}" for c in CONDS}, G[a], [round(v, 4) for v in thr[a]])
    for key in ("paired", "target_subset", "counts_by_fold", "fold_sizes"):
        print(key, out[key])
    print("coefficients", {n: (round(v["mean"], 2), [round(x, 2) for x in v["by_fold"]]) for n, v in out["coefficients"].items()})
    print("improves within limits:", better, "| advances:", out["candidate_advances"])
    return 0


if __name__ == "__main__":
    sys.exit({"screen": screen}[sys.argv[1]]())
