"""C9: truncated pretrained YAMNet features + logistic head at the firmware window cadence. Protocol: ml/c9/PROTOCOL.md

  python -B ml/c9/c9.py declare                 hash protocol, code, tests and inputs (before any feature)
  python -B ml/c9/c9.py extract WORKER N        resumable development features -> ml/data/c9/
  python -B ml/c9/c9.py screen                  once -> ml/reports/c9_results.json
  python -B ml/c9/c9.py board                   once, after the screen -> ml/reports/c9_board_check.json
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import os
import pathlib
import sys
import warnings

sys.dont_write_bytecode = True
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ.setdefault(_v, "2")
import numpy as np  # noqa: E402

ML = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ML / "c6")]
import c6  # noqa: E402  (records, excerpt, window_gain, wilson, paths; adds ml, ml/c2, benchmark and LiteRT paths)

bm = c6.bm
OUT, REP = ML / "data" / "c9", ML / "reports"
DECLARED, RESULTS, BOARD = REP / "c9_protocol_declared.json", REP / "c9_results.json", REP / "c9_board_check.json"
MODELS = OUT / "fold_models.json"
SNAP = pathlib.Path(r"C:\Users\John Paul\Documents\ChatGPT\JP\output\bca182_pcm_snapshot_r2_20261126\capture")
GOOGLE = c6.BD / "models" / "google.tflite"
CONDS = ("clean", "quiet")
CAPS = (0.015, 0.025)
FLOORS = (0.85, 0.60)
HOP, SPAN_Y = 16384, 15600
T_CUT, T_EMB = 77, 115
EXCERPT, SHIFT = c6.EXCERPT, 6400
QUIET = ((-64, -59), (-66, -61))
VERSIONS = {"c0": None, "c1": ((-50, -20), (-66, -50)), "q0": QUIET, "q1": QUIET}
CLEAN_KINDS = frozenset(("clean", "c0", "c1"))
MAX_CLIPS, CHUNK = 4, 20
C_GRID = (0.0001, 0.0003, 0.001, 0.003, 0.01, 0.03)
ARMS = ("candidate", "ceiling")


def fold_of(group):
    return int(hashlib.sha256(("context-screen:" + group).encode()).hexdigest(), 16) % 5


def seed_of(text):
    return int(hashlib.sha256(text.encode()).hexdigest()[:8], 16)


# ------------------------------------------------------------------ features
class Net:
    """google.tflite with intermediate tensors kept (no delegate, so the tensors stay readable)."""

    def __init__(self):
        from ai_edge_litert.interpreter import Interpreter, OpResolverType
        self.m = Interpreter(model_path=str(GOOGLE), num_threads=1, experimental_preserve_all_tensors=True,
                             experimental_op_resolver_type=OpResolverType.BUILTIN_WITHOUT_DEFAULT_DELEGATES)
        self.m.allocate_tensors()
        self.inp = self.m.get_input_details()[0]["index"]
        self.out = self.m.get_output_details()[0]["index"]
        d = {t["index"]: t for t in self.m.get_tensor_details()}
        assert tuple(d[T_CUT]["shape"]) == (1, 6, 4, 512) and tuple(d[T_EMB]["shape"]) == (1, 1, 1, 1024)
        self.q = {i: d[i]["quantization"] for i in (T_CUT, T_EMB)}
        self.cry = bm.Pretrained(GOOGLE, Interpreter).cry_class

    def _real(self, i):
        scale, zero = self.q[i]
        return (self.m.get_tensor(i)[0].astype(np.float32) - zero) * np.float32(scale)

    def window(self, samples):
        """samples: 15600 float32 values in [-1, 1) -> (tensor 77 as (24, 512), embedding (1024,), cry score)."""
        self.m.set_tensor(self.inp, (samples * c6.window_gain(samples)).astype(np.float32))
        self.m.invoke()
        return (self._real(T_CUT).reshape(24, 512), self._real(T_EMB).reshape(1024),
                float(self.m.get_tensor(self.out)[0][self.cry]))


def pool(cuts, embs, bmfeat):
    """Two consecutive windows -> candidate (1096,) and ceiling (1096,) input vectors."""
    cuts, embs, b = np.stack(cuts), np.stack(embs), np.asarray(bmfeat, np.float32)
    assert cuts.shape == (2, 24, 512) and embs.shape == (2, 1024) and b.shape == (2, 72)
    flat, b = cuts.reshape(48, 512), b.mean(axis=0)
    return (np.concatenate([flat.mean(axis=0), flat.max(axis=0), b]).astype(np.float32),
            np.concatenate([embs.mean(axis=0), b]).astype(np.float32))


def features(net, ext, pcm):
    """First two firmware windows of int16 audio -> (candidate, ceiling, first BMFEAT1 vector, first cry score)."""
    F = ext(pcm)[:2]
    s = pcm.astype(np.float32) / 32768
    W = [net.window(s[k * HOP:k * HOP + SPAN_Y]) for k in range(2)]
    cand, ceil = pool([w[0] for w in W], [w[1] for w in W], F)
    return cand, ceil, F[0], W[0][2]


def loudest(x):
    """c6.excerpt start index, or None if the clip is not eligible."""
    off = np.arange(0, len(x) - EXCERPT + 1, bm.RATE // 20)
    if not off.size or np.max(np.abs(x)) < 0.0001:
        return None
    e = np.r_[0.0, np.cumsum(x.astype(np.float64) ** 2)]
    return int(off[np.argmax(e[off + EXCERPT] - e[off])])


def version_audio(x, start, clip_id, version, render):
    rng = np.random.default_rng(seed_of(f"c9:{clip_id}:{version}"))
    s = int(np.clip(start + rng.integers(-SHIFT, SHIFT + 1), 0, len(x) - EXCERPT))
    y, levels = x[s:s + EXCERPT], VERSIONS[version]
    return y if levels is None else render(y, rng, *levels, pad=False)[0]


def cached():
    rows = {}
    for p in sorted((ML / "data" / "c6").glob("dev_*.jsonl")):
        for line in open(p, encoding="utf-8"):
            r = json.loads(line)
            if r["eligible"]:
                rows[r["group"]] = r
    assert len(rows) == 1075 and sum(r["cry"] for r in rows.values()) == 148
    return rows


def extract(worker, n):
    check_declared()
    from audio_io import load, to_pcm
    from featlib import Extractor
    from sim import render
    OUT.mkdir(parents=True, exist_ok=True)
    by, ref = c6.records("dev"), cached()
    groups = sorted(ref)
    chunks = [i for i in range(0, len(groups), CHUNK) if (i // CHUNK) % n == worker]
    net = Net()
    with Extractor() as ext:
        for done, ci in enumerate(chunks, 1):
            path = OUT / f"feat_{ci // CHUNK:03d}.npz"
            if path.exists():
                continue
            cand, ceil, meta = [], [], []

            def add(audio, **info):
                pcm = to_pcm(audio)
                a, b, f0, y0 = features(net, ext, pcm)
                cand.append(a), ceil.append(b), meta.append(info)
                return f0, y0
            for g in groups[ci:ci + CHUNK]:
                used = 0
                for rec in by[g]:
                    p = ML / "data" / "raw" / rec["path"]
                    x = load(str(p), max_seconds=5.0) if p.is_file() else None
                    start = loudest(x) if x is not None else None
                    if start is None:
                        continue
                    base = dict(group=g, clip=rec["clip_id"], cry=rec["label"] == "cry",
                                category="cry" if rec["label"] == "cry" else rec["category"])
                    assert base["cry"] == ref[g]["cry"]
                    if used == 0:
                        assert rec["clip_id"] == ref[g]["clip"]
                        audio = x[start:start + EXCERPT]
                        assert np.array_equal(audio, c6.excerpt(x))
                        for cond, levels in bm.CONDITIONS.items():
                            y = audio if levels is None else render(audio, np.random.default_rng(seed_of(rec["clip_id"])),
                                                                    *levels, pad=False)[0]
                            f0, y0 = add(y, kind=cond, **base)
                            if not (np.array_equal(f0, np.array(ref[g][cond]["X"][0], np.float32))
                                    and y0 == ref[g][cond]["yamnet"][0]):
                                raise SystemExit(f"STOP: {g} {cond} does not reproduce the C6 cache")
                    for v in VERSIONS:
                        add(version_audio(x, start, rec["clip_id"], v, render), kind=v, **base)
                    used += 1
                    if used == MAX_CLIPS:
                        break
                assert used, g
            tmp = path.with_suffix(".tmp.npz")
            np.savez(tmp, cand=np.stack(cand), ceil=np.stack(ceil), meta=np.array(json.dumps(meta)))
            tmp.replace(path)
            print(f"worker {worker}: chunk {done}/{len(chunks)} ({len(meta)} rows)", flush=True)
    print(f"worker {worker}: complete", flush=True)
    return 0


def load_features():
    files = sorted(OUT.glob("feat_[0-9][0-9][0-9].npz"))
    assert len(files) == math.ceil(1075 / CHUNK), f"{len(files)} feature files"
    X, meta = {a: [] for a in ARMS}, []
    for p in files:
        with np.load(p) as d:
            X["candidate"].append(d["cand"])
            X["ceiling"].append(d["ceil"])
            meta += json.loads(str(d["meta"]))
    X = {a: np.concatenate(v) for a, v in X.items()}
    assert all(v.shape == (len(meta), 1096) and np.isfinite(v).all() for v in X.values())
    return X, meta, files


# ------------------------------------------------------------------ head
def row_weights(cry, group, clean_kind):
    """Equal class mass, equal group mass within a class, half clean-type and half quiet-type within a group."""
    w = np.zeros(len(cry))
    for label in (False, True):
        idx = np.flatnonzero(cry == label)
        names, inv = np.unique(group[idx], return_inverse=True)
        for k in range(len(names)):
            rows = idx[inv == k]
            for part in (rows[clean_kind[rows]], rows[~clean_kind[rows]]):
                assert len(part), "a group is missing clean-type or quiet-type rows"
                w[part] = 0.25 / len(names) / len(part)
    return w * len(w)


def fit_head(X, cry, w, C):
    from sklearn.exceptions import ConvergenceWarning
    from sklearn.linear_model import LogisticRegression
    X = X.astype(np.float64)
    mean, scale = X.mean(axis=0), X.std(axis=0)
    scale[scale < 1e-6] = 1.0
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        m = LogisticRegression(C=C, max_iter=5000, tol=1e-6).fit((X - mean) / scale, cry, sample_weight=w)
    return {"mean": mean, "scale": scale, "coef": m.coef_[0], "intercept": float(m.intercept_[0]), "C": C,
            "converged": not any(issubclass(c.category, ConvergenceWarning) for c in caught)}


def head_logit(h, X):
    return ((X.astype(np.float64) - h["mean"]) / h["scale"]) @ h["coef"] + h["intercept"]


def balanced_loss(z, cry):
    """Class-balanced log loss; z has one column per condition."""
    loss = np.logaddexp(0, np.where(cry[:, None], -z, z))
    return float(0.5 * loss[cry].mean() + 0.5 * loss[~cry].mean())


def cut_for(scores, cry):
    """Lowest threshold within both caps; scores: (groups, conditions)."""
    neg = np.sort(scores[~cry], axis=0)[::-1]
    return float(np.nextafter(max(neg[int(len(neg) * cap), i] for i, cap in enumerate(CAPS)), np.inf))


def gates(counts):
    nc, nn = counts["clean"]["cries"], counts["clean"]["noncry"]
    need = [math.ceil(f * nc - 1e-9) for f in FLOORS]
    most = [math.floor(c * nn + 1e-9) for c in CAPS]
    out = {}
    for i, cond in enumerate(CONDS):
        out[f"{cond}_recall"] = counts[cond]["detected"] >= need[i]
        out[f"{cond}_false_alerts"] = counts[cond]["false_alerts"] <= most[i]
    return out


def tally(alert, cry, cats):
    out = {}
    for i, cond in enumerate(CONDS):
        a = alert[:, i]
        tp, fp, nc, nn = int(a[cry].sum()), int(a[~cry].sum()), int(cry.sum()), int((~cry).sum())
        fc = {}
        for c in cats[a & ~cry]:
            fc[str(c)] = fc.get(str(c), 0) + 1
        out[cond] = {"detected": tp, "cries": nc, "recall_ci95": c6.wilson(tp, nc), "false_alerts": fp, "noncry": nn,
                     "fa_ci95": c6.wilson(fp, nn), "fa_categories": dict(sorted(fc.items(), key=lambda kv: -kv[1]))}
    return out


def run_screen(X, meta):
    """Declared screen for both arms. X: {arm: rows x inputs}; meta: one dict per row."""
    group = np.array([m["group"] for m in meta])
    kind = np.array([m["kind"] for m in meta])
    cry = np.array([m["cry"] for m in meta])
    clean_kind = np.isin(kind, sorted(CLEAN_KINDS))
    names = np.unique(group)
    fold_g = np.array([fold_of(g) for g in names])
    fold = fold_g[np.searchsorted(names, group)]
    ev = np.full((len(names), 2), -1)
    for i, (g, k) in enumerate(zip(group, kind)):
        if k in CONDS:
            slot = (np.searchsorted(names, g), CONDS.index(k))
            assert ev[slot] < 0, "duplicate scoring row"
            ev[slot] = i
    assert (ev >= 0).all(), "missing scoring row"
    ycry = cry[ev[:, 0]]
    cats = np.array([meta[i]["category"] for i in ev[:, 0]])
    res, models = {}, {}

    def fit(arm, folds, C):
        r = np.isin(fold, folds)
        return fit_head(X[arm][r], cry[r], row_weights(cry[r], group[r], clean_kind[r]), C)

    def score(arm, h, g):
        return np.stack([head_logit(h, X[arm][ev[g, i]]) for i in range(2)], axis=1)
    for arm in ARMS:
        S, alert, cuts, chosen, conv = np.full((len(names), 2), np.nan), np.zeros((len(names), 2), bool), [], [], []
        for k in range(5):
            cal, train = (k + 1) % 5, [f for f in range(5) if f not in (k, (k + 1) % 5)]
            loss = []
            for C in C_GRID:
                z = np.full((len(names), 2), np.nan)
                for inner in train:
                    h = fit(arm, [f for f in train if f != inner], C)
                    z[fold_g == inner] = score(arm, h, fold_g == inner)
                    conv.append(h["converged"])
                t = np.isin(fold_g, train)
                loss.append(balanced_loss(z[t], ycry[t]))
            C = C_GRID[int(np.argmin(loss))]
            h = fit(arm, train, C)
            conv.append(h["converged"])
            cut = cut_for(score(arm, h, fold_g == cal), ycry[fold_g == cal])
            S[fold_g == k] = score(arm, h, fold_g == k) - cut
            alert[fold_g == k] = S[fold_g == k] >= 0
            cuts.append(cut), chosen.append({"C": C, "inner_losses": loss})
            if arm == "candidate":
                models[k] = {**{a: (v.tolist() if isinstance(v, np.ndarray) else v) for a, v in h.items()}, "cut": cut}
            print(f"{arm}: fold {k + 1}/5 fitted (C={C})", flush=True)
        counts = tally(alert, ycry, cats)
        pooled = cut_for(S, ycry)
        g = gates(counts)
        res[arm] = {"conditions": counts, "gates": g, "passes": arm == "candidate" and all(g.values()),
                    "advances_allowed": arm == "candidate", "fold_cuts_logit": cuts, "selection": chosen,
                    "fits": len(conv), "all_fits_converged": all(conv),
                    "pooled_threshold_diagnostic": {"cut_on_margins": pooled,
                                                    "conditions": tally(S >= pooled, ycry, cats)},
                    "groups": [{"group": str(n), "cry": bool(c), "category": str(t), "fold": int(f),
                                "margin": [float(v) for v in s], "alert": [bool(v) for v in a]}
                               for n, c, t, f, s, a in zip(names, ycry, cats, fold_g, S, alert)]}
    return res, models


# ------------------------------------------------------------------ commands
def declared_inputs():
    return {str(p): c6.sha(p) for p in
            [ML / "c9" / "PROTOCOL.md", pathlib.Path(__file__).resolve(), ML / "tests" / "test_c9.py", ML / "c6" / "c6.py",
             ML / "c2" / "sim.py", ML / "audio_io.py", ML / "featlib.py", ML.parent / "src" / "audio" / "features.c",
             ML / "manifest" / "splits.json", ML / "manifest" / "sources.csv", c6.BD / "benchmark.py", GOOGLE,
             *sorted((ML / "data" / "c6").glob("dev_*.jsonl"))]}


def declare():
    if DECLARED.exists() or OUT.exists():
        raise SystemExit("already declared, or C9 features exist")
    DECLARED.write_text(json.dumps({"declared_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                                    "sha256": declared_inputs()}, indent=1) + "\n", encoding="utf-8")
    print(DECLARED.read_text(encoding="utf-8"))
    return 0


def check_declared():
    d = json.loads(DECLARED.read_text(encoding="utf-8"))["sha256"]
    now = declared_inputs()
    if d != now:
        raise SystemExit("STOP: changed since declaration: " + ", ".join(k for k in {**d, **now} if d.get(k) != now.get(k)))


def screen():
    check_declared()
    if RESULTS.exists() or MODELS.exists():
        raise SystemExit("the screen runs ONCE")
    X, meta, files = load_features()
    hashes = {p.name: c6.sha(p) for p in files}
    res, models = run_screen(X, meta)
    check_declared()
    MODELS.write_text(json.dumps(models), encoding="utf-8")
    kinds = {}
    for m in meta:
        kinds[m["kind"]] = kinds.get(m["kind"], 0) + 1
    RESULTS.write_text(json.dumps({"declared_sha256": c6.sha(DECLARED), "rows": len(meta), "rows_by_kind": kinds,
                                   "feature_files_sha256": hashes, "fold_models_sha256": c6.sha(MODELS),
                                   "results": res}, indent=1) + "\n", encoding="utf-8")
    for arm, r in res.items():
        c, p = r["conditions"], r["pooled_threshold_diagnostic"]["conditions"]
        for name, t in ((arm, c), (arm + " (pooled threshold, diagnostic)", p)):
            print(f"{name:45s} cries {t['clean']['detected']}/{t['quiet']['detected']}  "
                  f"false alerts {t['clean']['false_alerts']}/{t['quiet']['false_alerts']}")
        print("  gates", r["gates"], "PASS" if r["passes"] else "does not advance")
    return 0


def board():
    check_declared()
    if not RESULTS.exists():
        raise SystemExit("run the screen first")
    if BOARD.exists():
        raise SystemExit("the board check runs ONCE")
    if json.loads(RESULTS.read_text(encoding="utf-8"))["fold_models_sha256"] != c6.sha(MODELS):
        raise SystemExit("STOP: fold models changed after the screen")
    import soundfile as sf
    from featlib import Extractor
    models = json.loads(MODELS.read_text(encoding="utf-8"))
    heads = [{**m, **{k: np.array(m[k]) for k in ("mean", "scale", "coef")}} for m in models.values()]
    trials = [json.loads(line) for line in open(SNAP / "trials.jsonl", encoding="utf-8") if line.strip()]
    dev = set(cached())
    assert [t["snapshot"] for t in trials] == list(range(1, 13)) and not dev & {t["group"] for t in trials}
    out, net = [], Net()
    with Extractor() as ext:
        for t in trials:
            pcm, sr = sf.read(str(SNAP / f"{t['snapshot']:02d}.wav"), dtype="int16")
            if sr != 16000 or pcm.shape != (36864,) or hashlib.sha256(pcm.tobytes()).hexdigest() != t["pcm_sha256"]:
                raise SystemExit(f"STOP: snapshot {t['snapshot']} does not match its record")
            cand, _, _, _ = features(net, ext, pcm)
            margins = [float(head_logit(h, cand[None])[0] - h["cut"]) for h in heads]
            hits = sum(m >= 0 for m in margins)
            level = ("quieter" if t["clip"].endswith("@35dbfs") else "standard") if t["label"] == "cry" else "control"
            out.append({"snapshot": t["snapshot"], "label": t["label"], "level": level, "clip": t["clip"],
                        "fold_margins": margins, "models_alerting": hits, "alert": hits >= 3})
    BOARD.write_text(json.dumps({"results_sha256": c6.sha(RESULTS), "rule": "alert if >= 3 of 5 fold models",
                                 "gating": False, "snapshots": out}, indent=1) + "\n", encoding="utf-8")
    for r in out:
        print(r["snapshot"], r["label"], r["level"], r["models_alerting"], "ALERT" if r["alert"] else "-",
              [round(m, 2) for m in r["fold_margins"]])
    return 0


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "extract":
        sys.exit(extract(int(sys.argv[2]), int(sys.argv[3])))
    sys.exit({"declare": declare, "screen": screen, "board": board}[cmd]())
