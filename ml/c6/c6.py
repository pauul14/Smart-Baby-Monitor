"""C6: frozen detector + YAMNet score combination (laptop comparison). Protocol: ml/c6/PROTOCOL.md.

  python -B ml/c6/c6.py score dev|check [worker nworkers]   per-window scores (check needs c6_frozen.json)
  python -B ml/c6/c6.py select                              development only -> ml/reports/c6_frozen.json
  python -B ml/c6/c6.py report                              check, ONCE -> ml/reports/c6_results.json
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import os
import pathlib
import sys
import warnings

sys.dont_write_bytecode = True
import numpy as np  # noqa: E402

ML = pathlib.Path(__file__).resolve().parents[1]
BD = pathlib.Path(r"C:\Users\John Paul\Documents\ChatGPT\JP\output\bca182_pretrained_benchmark_20261129")
RT = pathlib.Path(os.environ.get("LOCALAPPDATA", "")) / "Temp" / "Bca182LiteRTBenchmark"
sys.path[:0] = [str(ML), str(ML / "c2")]
sys.path.append(str(BD))
sys.path.append(str(RT))
import benchmark as bm  # noqa: E402  (Codex benchmark: Pretrained, window_score, CONDITIONS, CAPS, CATEGORIES)
from test_model_parity_helper import prob  # noqa: E402

OUT, REP = ML / "data" / "c6", ML / "reports"
FROZEN = REP / "c6_frozen.json"
STARTS, SPAN_F, SPAN_Y, EXCERPT = (0, 7680, 15360), 16640, 15600, 33600
GAIN = 10 ** 1.5
CONDS = tuple(bm.CONDITIONS)
BASE_THR, BENCH_THR, SEED = 0.94, 1 / 256, 182
SNAP_GROUPS = {"dac:03addcfb-354e-416d-bf32-260cf47f7060", "dac:2294e2b2-8e36-4da6-a898-b947cb9446ab",
               "dac:7a864194-4b6b-4850-abbf-0c2a8170107b", "dac:2ee636fb-bd76-4118-a0ef-82fafc32301f",
               "esc50:109759", "esc50:34119"}


def fold_of(group):
    return int(hashlib.sha256(group.encode()).hexdigest(), 16) % 5


def sha(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


# ------------------------------------------------------------------ clips
def hw09_val_groups():
    return {r["group"] for b in ("v30", "v36")
            for r in csv.DictReader(open(ML / "manifest" / f"playback_hw09_{b}.csv", encoding="utf-8"))}


def records(which):
    """Candidate clips per group, in benchmark hash order. Only the train (dev) or val (check) split is returned."""
    split = {"dev": "train", "check": "val"}[which]
    excluded = SNAP_GROUPS if which == "dev" else hw09_val_groups()
    clips = json.loads((ML / "manifest" / "splits.json").read_text(encoding="utf-8"))["clips"]
    ids = {c["clip_id"] for c in clips if c["split"] == split and c["group"] not in excluded}
    with (ML / "manifest" / "sources.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["clip_id"] in ids]
    rows.sort(key=lambda r: hashlib.sha256(("BCA182_1129:" + r["clip_id"]).encode()).hexdigest())
    by = {}
    for r in rows:
        by.setdefault(r["group"], []).append(r)
    return by


def excerpt(x):
    """Same loudest-2.1 s rule as benchmark.corpus; None if the clip is not eligible."""
    off = np.arange(0, len(x) - EXCERPT + 1, bm.RATE // 20)
    if not off.size or np.max(np.abs(x)) < 0.0001:
        return None
    e = np.r_[0.0, np.cumsum(x.astype(np.float64) ** 2)]
    s = int(off[np.argmax(e[off + EXCERPT] - e[off])])
    return x[s:s + EXCERPT]


# ------------------------------------------------------------------ scoring
def window_gain(w):
    return min(GAIN, 0.98 / max(float(np.max(np.abs(w))), 1e-10))


def yamnet_windows(model, samples, gain_fn=window_gain):
    out = []
    for s in STARTS:
        w = samples[s:s + SPAN_Y]
        model.model.set_tensor(model.input["index"], (w * gain_fn(w)).astype(np.float32))
        model.model.invoke()
        out.append(float(model.model.get_tensor(model.output["index"])[0][model.cry_class]))
    return out


def score(which, worker=0, nworkers=1):
    if which == "check" and not FROZEN.exists():
        raise SystemExit("check clips may be scored only after c6_frozen.json exists")
    from ai_edge_litert.interpreter import Interpreter
    from audio_io import load, to_pcm
    from featlib import Extractor
    from sim import render
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{which}_{worker}of{nworkers}.jsonl"
    done = {json.loads(line)["group"] for line in open(path, encoding="utf-8")} if path.exists() else set()
    base = json.loads((ML / "models" / "model.json").read_text())
    google = BD / "models" / "google.tflite"
    assert sha(google) == json.loads((BD / "results.json").read_text())["model_sha256"]["google"]
    model = bm.Pretrained(google, Interpreter)
    groups = [g for i, g in enumerate(sorted(records(which).items())) if i % nworkers == worker]
    with Extractor() as ext, open(path, "a", encoding="utf-8") as f:
        for i, (group, clips) in enumerate(groups, 1):
            if group in done:
                continue
            rec, audio = None, None
            for r in clips:
                p = ML / "data" / "raw" / r["path"]
                audio = excerpt(load(str(p), max_seconds=5.0)) if p.is_file() else None
                if audio is not None:
                    rec = r
                    break
            row = {"group": group, "eligible": rec is not None}
            if rec is not None:
                cry = rec["label"] == "cry"
                row.update(clip=rec["clip_id"], cry=cry, category="cry" if cry else rec["category"], fold=fold_of(group))
                seed = int(hashlib.sha256(rec["clip_id"].encode()).hexdigest()[:8], 16)
                for cond, levels in bm.CONDITIONS.items():
                    x = audio if levels is None else render(audio, np.random.default_rng(seed), *levels, pad=False)[0]
                    pcm = to_pcm(x)
                    s = pcm.astype(np.float32) / 32768
                    F = np.concatenate([ext(pcm[a:a + SPAN_F]) for a in STARTS])
                    assert F.shape == (3, 72)
                    d = {"X": [[float(v) for v in w] for w in F], "frozen": [float(v) for v in prob(base, F)],
                         "frozen_deployed": [float(v) for v in prob(base, ext(pcm))], "yamnet": yamnet_windows(model, s)}
                    if which == "check":                       # reference only: benchmark label-dependent clip gain
                        g = min(1.0 if levels is None else GAIN, 0.98 / max(float(np.max(np.abs(s))), 1e-10))
                        d["yamnet_bench"] = yamnet_windows(model, s, lambda w, g=g: g)
                    row[cond] = d
            f.write(json.dumps(row) + "\n")
            f.flush()
            if i % 50 == 0:
                print(f"{which} worker {worker}: {i}/{len(groups)}", flush=True)
    print(f"{which} worker {worker}: complete ({len(groups)} groups)", flush=True)
    return 0


def rows(which):
    expected = set(records(which))
    got = {}
    for p in sorted(OUT.glob(f"{which}_*of*.jsonl")):
        for line in open(p, encoding="utf-8"):
            r = json.loads(line)
            assert r["group"] not in got, "duplicate group"
            got[r["group"]] = r
    assert set(got) == expected, f"{which}: {len(got)}/{len(expected)} groups scored"
    return [got[g] for g in sorted(got) if got[g]["eligible"]]


# ------------------------------------------------------------------ combination + thresholds
def logit(p, eps):
    p = np.clip(np.asarray(p, float), eps, 1 - eps)
    return np.log(p / (1 - p))


def inputs(frozen, yamnet):
    return np.stack([logit(frozen, 1e-6), logit(yamnet, 1 / 512)], axis=-1)


def fit_combo(Z, y):
    from sklearn.linear_model import LogisticRegression
    mean, scale = Z.mean(axis=0), Z.std(axis=0)
    scale = np.where(scale < 1e-6, 1.0, scale)
    m = LogisticRegression(C=1.0, class_weight="balanced", max_iter=1000).fit((Z - mean) / scale, y)
    return {"mean": mean.tolist(), "scale": scale.tolist(), "coef": m.coef_[0].tolist(), "intercept": float(m.intercept_[0])}


def combo_prob(c, Z):
    return 1 / (1 + np.exp(-(((Z - c["mean"]) / c["scale"]) @ np.array(c["coef"]) + c["intercept"])))


def allowed(n, cap):
    return int(math.floor(n * cap + 1e-9))


def choose_threshold(scores, cry):
    """scores: {condition: per-clip score}. Lowest threshold within every cap."""
    t = [0.0]
    for cond, cap in bm.CAPS.items():
        neg = np.sort(np.asarray(scores[cond])[~cry])[::-1]
        t.append(float(np.nextafter(neg[allowed(len(neg), cap)], np.inf)))
    return max(t)


def clip_scores(windows3):
    return np.array([bm.window_score(np.asarray(w, float)) for w in windows3])


def wilson(k, n, z=1.959964):
    if n == 0:
        return [0.0, 1.0]
    p, d = k / n, 1 + z * z / n
    c, h = (p + z * z / (2 * n)) / d, z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0.0, c - h), 3), round(min(1.0, c + h), 3)]


def mcnemar(a, b):
    """Exact one-sided p that detector a finds more than b on the same items."""
    a, b = np.asarray(a, bool), np.asarray(b, bool)
    up, down = int((a & ~b).sum()), int((~a & b).sum())
    n = up + down
    return up, down, (sum(math.comb(n, i) for i in range(up, n + 1)) / 2 ** n if n else 1.0)


def tally(alert, R):
    cry = np.array([r["cry"] for r in R])
    hard = np.array([r["category"] in bm.CATEGORIES for r in R])
    out = {}
    for cond in CONDS:
        a = np.asarray(alert[cond], bool)
        tp, nc, fp, nn = int(a[cry].sum()), int(cry.sum()), int(a[~cry].sum()), int((~cry).sum())
        cats = {}
        for r, hit in zip(R, a):
            if hit and not r["cry"]:
                cats[r["category"]] = cats.get(r["category"], 0) + 1
        out[cond] = {"tp": tp, "cries": nc, "recall_ci95": wilson(tp, nc), "fp": fp, "noncry": nn,
                     "fa_ci95": wilson(fp, nn), "fp_allowed": allowed(nn, bm.CAPS[cond]),
                     "hard_fp": int(a[hard & ~cry].sum()), "hard_noncry": int((hard & ~cry).sum()),
                     "fp_categories": dict(sorted(cats.items(), key=lambda kv: -kv[1]))}
    out["within_caps"] = all(out[c]["fp"] <= out[c]["fp_allowed"] for c in CONDS)
    return out


def surrogate_scores(R):
    """Frozen recipe refitted without each fold's groups -> out-of-fold window probabilities for development clips."""
    from sklearn.exceptions import ConvergenceWarning
    from sklearn.neural_network import MLPClassifier
    d = np.load(ML / "data" / "cache" / "features_train.npz")
    X, y, fold = d["X"], d["y"], np.array([fold_of(str(g)) for g in d["group"]])
    out = {c: np.full((len(R), 3), np.nan) for c in CONDS}
    for k in range(5):
        Xt, yt = X[fold != k], y[fold != k]
        mean, scale = Xt.mean(axis=0), Xt.std(axis=0)
        scale[scale < 1e-6] = 1.0
        Z = (Xt - mean) / scale
        rng = np.random.default_rng(SEED)
        pos, neg = np.where(yt == 1)[0], np.where(yt == 0)[0]
        idx = np.concatenate([np.arange(len(yt)), rng.choice(pos, size=max(0, len(neg) - len(pos)), replace=True)])
        m = MLPClassifier(hidden_layer_sizes=(32,), alpha=1e-1, max_iter=600, random_state=SEED, learning_rate_init=1e-3)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", ConvergenceWarning)
            m.fit(Z[idx], yt[idx])
        sel = [i for i, r in enumerate(R) if r["fold"] == k]
        for c in CONDS:
            W = np.array([R[i][c]["X"] for i in sel], np.float32).reshape(-1, 72)
            out[c][sel] = m.predict_proba((W - mean) / scale)[:, 1].reshape(-1, 3)
    assert all(np.isfinite(v).all() for v in out.values())
    return out


def select():
    if FROZEN.exists():
        raise SystemExit("c6_frozen.json exists")
    assert not list(OUT.glob("check_*")), "check clips were scored before selection"
    R = rows("dev")
    cry, fold = np.array([r["cry"] for r in R]), np.array([r["fold"] for r in R])
    sur = surrogate_scores(R)
    yam = {c: np.array([r[c]["yamnet"] for r in R]) for c in CONDS}
    Z = {c: inputs(sur[c], yam[c]) for c in CONDS}

    def fit_on(mask):
        ZZ = np.concatenate([Z[c][mask].reshape(-1, 2) for c in CONDS])
        yy = np.concatenate([np.repeat(cry[mask], 3) for _ in CONDS]).astype(int)
        return fit_combo(ZZ, yy)
    oof = {c: np.full((len(R), 3), np.nan) for c in CONDS}
    for k in range(5):
        m = fit_on(fold != k)
        for c in CONDS:
            oof[c][fold == k] = combo_prob(m, Z[c][fold == k])
    sc = {"frozen_cal": {c: clip_scores(sur[c]) for c in CONDS}, "yamnet": {c: clip_scores(yam[c]) for c in CONDS},
          "combo": {c: clip_scores(oof[c]) for c in CONDS}}
    thr = {a: choose_threshold(s, cry) for a, s in sc.items()}
    alert = {a: {c: sc[a][c] >= thr[a] for c in CONDS} for a in sc}
    alert["frozen_shared"] = {c: sc["frozen_cal"][c] >= BASE_THR for c in CONDS}
    alert["either"] = {c: alert["frozen_shared"][c] | alert["yamnet"][c] for c in CONDS}
    insample = {c: clip_scores([r[c]["frozen"] for r in R]) >= BASE_THR for c in CONDS}
    out = {"protocol_sha256": sha(ML / "c6" / "PROTOCOL.md"), "code_sha256": sha(__file__),
           "benchmark_sha256": sha(BD / "benchmark.py"), "google_sha256": sha(BD / "models" / "google.tflite"),
           "frozen_model_sha256": sha(ML / "models" / "model.json"), "combo": fit_on(np.ones(len(R), bool)),
           "thresholds": thr, "dev": {a: tally(v, R) for a, v in alert.items()},
           "dev_note": "frozen_* and either use out-of-fold surrogates of the frozen recipe; combo is out of fold",
           "dev_real_frozen_in_sample_0.94": tally(insample, R)}
    FROZEN.write_text(json.dumps(out, indent=1) + "\n")
    show(out["dev"], thr)
    print("real frozen model on its own training clips (in-sample):", brief(out["dev_real_frozen_in_sample_0.94"]))
    print("combo", out["combo"])
    return 0


def brief(t):
    return {c: f"cries {t[c]['tp']}/{t[c]['cries']}, false {t[c]['fp']}/{t[c]['noncry']} (max {t[c]['fp_allowed']}), "
               f"hard {t[c]['hard_fp']}/{t[c]['hard_noncry']}" for c in CONDS} | {"within_caps": t["within_caps"]}


def show(T, thr=None):
    for a, t in T.items():
        print(f"{a:14s}", "" if not thr or a not in thr else f"thr {thr[a]:.6g}", brief(t))


def criteria(T, alert, R):
    """S1-S4 (PROTOCOL). T: tallies, alert: per-arm alerts; yamnet_bench is reference only."""
    cry = np.array([r["cry"] for r in R])
    up, down, p = mcnemar(np.asarray(alert["combo"]["quiet"])[cry], np.asarray(alert["frozen"]["quiet"])[cry])
    q = {a: t["quiet"]["tp"] for a, t in T.items()}
    rivals = [a for a, t in T.items() if a not in ("combo", "yamnet_bench") and t["within_caps"]]
    S = {"S1_caps": T["combo"]["within_caps"], "S2_quiet_vs_frozen": q["combo"] > q["frozen"] and p <= 0.05,
         "S3_two_more_than_capped_arms": all(q["combo"] >= q[a] + 2 for a in rivals),
         "S4_clean": T["combo"]["clean"]["tp"] >= T["frozen"]["clean"]["tp"] - 1}
    return S, {"only_combo": up, "only_frozen": down, "p_one_sided": p, "arms_within_caps": rivals}


def report():
    path = REP / "c6_results.json"
    if path.exists():
        raise SystemExit("c6_results.json exists: the check is scored ONCE")
    fz = json.loads(FROZEN.read_text())
    assert fz["protocol_sha256"] == sha(ML / "c6" / "PROTOCOL.md") and fz["code_sha256"] == sha(__file__)
    assert fz["frozen_model_sha256"] == sha(ML / "models" / "model.json")
    R, thr = rows("check"), fz["thresholds"]
    assert not {r["group"] for r in R} & set(records("dev"))
    win = lambda key: {c: np.array([r[c][key] for r in R]) for c in CONDS}  # noqa: E731
    fr, ya = win("frozen"), win("yamnet")
    alert = {"frozen": {c: clip_scores([r[c]["frozen_deployed"] for r in R]) >= BASE_THR for c in CONDS},
             "frozen_shared": {c: clip_scores(fr[c]) >= BASE_THR for c in CONDS},
             "frozen_cal": {c: clip_scores(fr[c]) >= thr["frozen_cal"] for c in CONDS},
             "yamnet": {c: clip_scores(ya[c]) >= thr["yamnet"] for c in CONDS}}
    alert["either"] = {c: alert["frozen_shared"][c] | alert["yamnet"][c] for c in CONDS}
    alert["combo"] = {c: clip_scores(combo_prob(fz["combo"], inputs(fr[c], ya[c]))) >= thr["combo"] for c in CONDS}
    alert["yamnet_bench"] = {c: clip_scores(win("yamnet_bench")[c]) >= BENCH_THR for c in CONDS}
    T = {a: tally(v, R) for a, v in alert.items()}
    S, test = criteria(T, alert, R)
    out = {"frozen_file_sha256": sha(FROZEN), "n_groups": len(R), "arms": T, "criteria": S, "mcnemar_quiet": test,
           "passes": all(S.values()),
           "alerts": [dict(group=r["group"], clip=r["clip"], category=r["category"],
                           **{f"{a}_{c}": bool(v[c][i]) for a, v in alert.items() for c in CONDS}) for i, r in enumerate(R)]}
    path.write_text(json.dumps(out, indent=1) + "\n")
    show(T, thr)
    print("criteria", S, test, "PASS" if out["passes"] else "FAIL")
    return 0


if __name__ == "__main__":
    if sys.argv[1] == "score":
        sys.exit(score(sys.argv[2], *(int(a) for a in sys.argv[3:5])))
    sys.exit({"select": select, "report": report}[sys.argv[1]]())
