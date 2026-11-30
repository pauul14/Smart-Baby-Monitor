"""C7: C6 combination + a small set of YAMNet class scores (development screen). Protocol: ml/c7/PROTOCOL.md.

  python -B ml/c7/c7.py score [worker nworkers]   class scores on the C6 development windows (must match the C6 cache)
  python -B ml/c7/c7.py screen                    all arms, ONCE -> ml/reports/c7_results.json
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import pathlib
import sys
import warnings
from itertools import combinations

sys.dont_write_bytecode = True
import numpy as np  # noqa: E402

ML = pathlib.Path(__file__).resolve().parents[1]
CX = pathlib.Path(r"C:\Users\John Paul\Documents\ChatGPT\JP\output\bca182_context_screen_20261129")
sys.path.insert(0, str(ML / "c6"))
sys.path.append(str(CX))
import c6  # noqa: E402
import screen as cs  # noqa: E402  (Codex: load_dev, fit_context, threshold_for, CONFUSERS)

OUT, REP = ML / "data" / "c7", ML / "reports"
RESULTS = REP / "c7_results.json"
CLASSES = ("Crying, sobbing", "Whimper", "Speech", "Laughter", "Baby laughter", "Cat", "Meow", "Creak")
CONDS, CAPS, FLOORS = c6.CONDS, {"clean": 0.015, "quiet": 0.025}, {"clean": 0.85, "quiet": 0.60}
C = 0.1
AGG = {"2of3": lambda w: np.median(w, axis=-1), "max": lambda w: np.max(w, axis=-1)}
PRIMARY, COMPARISONS = "candidate", ("c6", "strongest")


def fold_of(group):
    return int(hashlib.sha256(("context-screen:" + group).encode()).hexdigest(), 16) % 5


def dev_rows():
    """Eligible C6 development rows, in the order Codex's load_dev reads them. Check files are never opened."""
    out = []
    for p in sorted((ML / "data" / "c6").glob("dev_*.jsonl")):
        with open(p, encoding="utf-8") as f:
            out += [r for line in f if (r := json.loads(line))["eligible"]]
    return out


# ------------------------------------------------------------------ class scores
def score(worker=0, nworkers=1, out=OUT, limit=None):
    from ai_edge_litert.interpreter import Interpreter
    from audio_io import load, to_pcm
    from featlib import Extractor
    from sim import render
    bm = c6.bm
    google = c6.BD / "models" / "google.tflite"
    assert c6.sha(google) == json.loads(c6.FROZEN.read_text())["google_sha256"]
    model = bm.Pretrained(google, Interpreter)
    idx = [model.classes.index(n) for n in CLASSES]
    with (ML / "manifest" / "sources.csv").open(encoding="utf-8-sig", newline="") as f:
        path_of = {r["clip_id"]: r["path"] for r in csv.DictReader(f)}
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"dev_{worker}of{nworkers}.jsonl"
    done = {json.loads(line)["group"] for line in open(path, encoding="utf-8")} if path.exists() else set()
    todo = [r for i, r in enumerate(dev_rows()) if i % nworkers == worker][:limit]
    with Extractor() as ext, open(path, "a", encoding="utf-8") as f:
        for n, r in enumerate(todo, 1):
            if r["group"] in done:
                continue
            audio = c6.excerpt(load(str(ML / "data" / "raw" / path_of[r["clip"]]), max_seconds=5.0))
            seed = int(hashlib.sha256(r["clip"].encode()).hexdigest()[:8], 16)
            row = {"group": r["group"], "clip": r["clip"]}
            for cond, levels in bm.CONDITIONS.items():
                x = audio if levels is None else render(audio, np.random.default_rng(seed), *levels, pad=False)[0]
                pcm = to_pcm(x)
                s = pcm.astype(np.float32) / 32768
                F = np.concatenate([ext(pcm[a:a + c6.SPAN_F]) for a in c6.STARTS])
                if [[float(v) for v in w] for w in F] != r[cond]["X"]:
                    raise SystemExit(f"STOP: features differ from the C6 cache: {r['group']} {cond}")
                P = []
                for a in c6.STARTS:
                    w = s[a:a + c6.SPAN_Y]
                    model.model.set_tensor(model.input["index"], (w * c6.window_gain(w)).astype(np.float32))
                    model.model.invoke()
                    P.append(model.model.get_tensor(model.output["index"])[0].copy())
                if [float(p[model.cry_class]) for p in P] != r[cond]["yamnet"]:
                    raise SystemExit(f"STOP: YAMNet cry scores differ from the C6 cache: {r['group']} {cond}")
                row[cond] = [[float(p[i]) for i in idx] for p in P]
            f.write(json.dumps(row) + "\n")
            f.flush()
            if n % 50 == 0:
                print(f"worker {worker}: {n}/{len(todo)}", flush=True)
    print(f"worker {worker}: complete ({len(todo)} groups, all matched the C6 cache)", flush=True)
    return 0


def class_scores(R):
    """(n, 2, 3, 8) in R order; every development group exactly once."""
    got = {}
    for p in sorted(OUT.glob("dev_*of*.jsonl")):
        with open(p, encoding="utf-8") as f:
            for line in f:
                r = json.loads(line)
                assert r["group"] not in got, "duplicate group"
                got[r["group"]] = r
    assert set(got) == {r["group"] for r in R} and all(got[r["group"]]["clip"] == r["clip"] for r in R)
    A = np.array([[got[r["group"]][c] for c in CONDS] for r in R])
    assert A.shape == (len(R), 2, 3, len(CLASSES)) and np.isfinite(A).all()
    return A


# ------------------------------------------------------------------ frozen-recipe refits
def excluded(row_fold, outer):
    """Folds the refit scoring this row must not see: always the outer fold and the row's own fold."""
    cal = (outer + 1) % 5
    return frozenset((outer, cal)) if row_fold in (outer, cal) else frozenset((outer, row_fold))


def refit_scores(X, folds):
    """{excluded fold pair: window probabilities (n, 2, 3)}; NaN outside the two excluded folds."""
    from sklearn.exceptions import ConvergenceWarning
    from sklearn.neural_network import MLPClassifier
    d = np.load(ML / "data" / "cache" / "features_train.npz")
    Xa, ya, fa = d["X"], d["y"], np.array([fold_of(str(g)) for g in d["group"]])
    out = {}
    for pair in combinations(range(5), 2):
        keep = ~np.isin(fa, pair)
        Xt, yt = Xa[keep], ya[keep]
        mean, scale = Xt.mean(axis=0), Xt.std(axis=0)
        scale[scale < 1e-6] = 1.0
        rng = np.random.default_rng(c6.SEED)                 # same recipe as c6.surrogate_scores
        pos, neg = np.where(yt == 1)[0], np.where(yt == 0)[0]
        idx = np.concatenate([np.arange(len(yt)), rng.choice(pos, size=max(0, len(neg) - len(pos)), replace=True)])
        m = MLPClassifier(hidden_layer_sizes=(32,), alpha=1e-1, max_iter=600, random_state=c6.SEED, learning_rate_init=1e-3)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", ConvergenceWarning)
            m.fit(((Xt - mean) / scale)[idx], yt[idx])
        sel = np.isin(folds, pair)
        S = np.full(X.shape[:3], np.nan)
        W = X[sel].reshape(-1, 72).astype(np.float32)
        S[sel] = m.predict_proba((W - mean) / scale)[:, 1].reshape(-1, 2, 3)
        out[frozenset(pair)] = S
        print(f"refit without folds {pair}: {keep.sum()} training windows", flush=True)
    return out


def frozen_input(refits, folds, outer):
    S = np.empty((len(folds), 2, 3))
    for k in range(5):
        S[folds == k] = refits[excluded(k, outer)][folds == k]
    assert np.isfinite(S).all()
    return S


# ------------------------------------------------------------------ models, thresholds, gates
def fit_lr(Z, y, reg):
    from sklearn.linear_model import LogisticRegression
    mean, scale = Z.mean(axis=0), Z.std(axis=0)
    scale = np.where(scale < 1e-6, 1.0, scale)
    m = LogisticRegression(C=reg, class_weight="balanced", max_iter=1000).fit((Z - mean) / scale, y)
    return {"mean": mean, "scale": scale, "coef": m.coef_[0], "intercept": float(m.intercept_[0])}


def cut_for(clip, y):
    """Codex threshold_for, applied to already aggregated clip scores (n, 2)."""
    neg = np.sort(clip[~y], axis=0)[::-1]
    return float(np.nextafter(max(neg[int(len(neg) * cap), i] for i, cap in enumerate(CAPS.values())), np.inf))


def limits(cries, noncry):
    return {c: {"min_tp": math.ceil(cries * FLOORS[c] - 1e-9), "max_fp": math.floor(noncry * CAPS[c] + 1e-9)} for c in CONDS}


def gates(t):
    g = {}
    for c in CONDS:
        lim = limits(t[c]["cries"], t[c]["noncry"])[c]
        g[f"{c}_recall"], g[f"{c}_false_alerts"] = t[c]["tp"] >= lim["min_tp"], t[c]["fp"] <= lim["max_fp"]
    return g


def best_arm(T):
    ok = [a for a, t in T.items() if t["within_caps"]]
    key = lambda a: (T[a]["quiet"]["tp"], T[a]["clean"]["tp"], -T[a]["quiet"]["fp"] - T[a]["clean"]["fp"])  # noqa: E731
    return max(ok, key=key) if ok else None


def screen():
    if RESULTS.exists():
        raise SystemExit("c7_results.json exists: the screen is run ONCE")
    declared = json.loads((REP / "c7_protocol_declared.json").read_text())["file_sha256"]
    for rel, h in declared.items():
        assert c6.sha(ML.parent / rel) == h, f"{rel} changed after declaration"
    R = dev_rows()
    assert {r["group"] for r in R} <= set(c6.records("dev")) and len({r["group"] for r in R}) == len(R)
    yam, ctx, y, cats, folds = cs.load_dev(ML.parent)
    assert (y == [r["cry"] for r in R]).all() and (folds == [fold_of(r["group"]) for r in R]).all()
    confuser = np.isin(cats, list(cs.CONFUSERS))
    base = c6.logit(yam, 1 / 512)[..., None]
    extra = c6.logit(class_scores(R), 1 / 512)
    refits = refit_scores(ctx[..., 1:], folds)

    arms = {"candidate": ("cand", "2of3"), "c6": ("c6", "2of3"), "strongest": ("w3", "max"),
            "strongest_unweighted": ("w1", "max"), "c6_strongest": ("c6", "max"), "candidate_strongest": ("cand", "max")}
    alert = {a: np.zeros((len(R), 2), bool) for a in arms}
    thr, coefs = {a: [] for a in arms}, []
    for k in range(5):
        test, cal = folds == k, folds == (k + 1) % 5
        sc = test | cal
        fit = ~sc
        fz = c6.logit(frozen_input(refits, folds, k), 1e-6)[..., None]
        Z = {"c6": np.concatenate([fz, base], -1), "cand": np.concatenate([fz, base, extra], -1)}
        W = {"w3": cs.fit_context(ctx, y, confuser, fit, sc, 3.0), "w1": cs.fit_context(ctx, y, confuser, fit, sc, 1.0)}
        for name, reg in (("c6", 1.0), ("cand", C)):
            m = fit_lr(Z[name][fit].reshape(-1, Z[name].shape[-1]), np.repeat(y[fit], 6).astype(int), reg)
            W[name] = c6.combo_prob(m, Z[name][sc])
            if name == "cand":
                coefs.append(m["coef"])
        for a, (model, rule) in arms.items():
            clip = AGG[rule](W[model])
            t = cut_for(clip[cal[sc]], y[cal])
            alert[a][test] = clip[test[sc]] >= t
            thr[a].append(t)

    T = {a: c6.tally({c: v[:, i] for i, c in enumerate(CONDS)}, R) for a, v in alert.items()}
    ref = json.loads((CX / "confirmation_diagnostic.json").read_text())["results"]["best_only"]
    for c in CONDS:
        assert (T["strongest"][c]["tp"], T["strongest"][c]["fp"]) == \
            (ref["metrics"][c]["detected"], ref["metrics"][c]["false_alerts"]), "STOP: Codex best_only counts not reproduced"
    assert np.allclose(thr["strongest"], ref["thresholds"], rtol=0, atol=1e-6), "STOP: Codex thresholds not reproduced"

    G = {a: gates(t) for a, t in T.items()}
    paired = {}
    for b in COMPARISONS:
        up, down, p = c6.mcnemar(alert[PRIMARY][y, 1], alert[b][y, 1])
        paired[b] = {"only_candidate": up, f"only_{b}": down, "p_one_sided": p}
    names = ("frozen", "Baby cry, infant cry") + CLASSES
    K = np.array(coefs)
    out = {"declared_sha256": declared, "n_groups": len(R), "limits": limits(int(y.sum()), int((~y).sum())),
           "arms": T, "gates": G, "thresholds_by_fold": thr, "candidate_passes": all(G[PRIMARY].values()),
           "best_within_caps_descriptive": best_arm(T), "quiet_cries_paired": paired,
           "candidate_coefficients": {n: {"mean": float(K[:, i].mean()), "by_fold": K[:, i].tolist()} for i, n in enumerate(names)},
           "codex_best_only_reproduced": True,
           "alerts": [dict(group=r["group"], clip=r["clip"], category=r["category"], fold=int(folds[i]),
                           **{f"{a}_{c}": bool(v[i, j]) for a, v in alert.items() for j, c in enumerate(CONDS)})
                      for i, r in enumerate(R)]}
    RESULTS.write_text(json.dumps(out, indent=1) + "\n")
    for a, t in T.items():
        print(f"{a:21s}", {c: f"cries {t[c]['tp']}/{t[c]['cries']}, false {t[c]['fp']}/{t[c]['noncry']}" for c in CONDS},
              "gates", "PASS" if all(G[a].values()) else [g for g, ok in G[a].items() if not ok])
    print("paired quiet cries", paired)
    print("coefficients", {n: round(v["mean"], 3) for n, v in out["candidate_coefficients"].items()})
    print("best within caps (descriptive):", out["best_within_caps_descriptive"])
    print("CANDIDATE", "PASS" if out["candidate_passes"] else "FAIL")
    return 0


if __name__ == "__main__":
    sys.exit(score(*(int(a) for a in sys.argv[2:4])) if sys.argv[1] == "score" else {"screen": screen}[sys.argv[1]]())
