"""Candidate C5 = C4 patches + one-second BMFEAT1 context inputs + fold-internal hard negatives.
Protocol: ml/c5/PROTOCOL.md (hash ml/reports/c5_protocol_declared.json). Reuses ml/c4 code and cached patches.

  python ml/c5/c5.py ctx train|val [worker nworkers]   re-render (C4 seeds), verify cached patches, write context
  python ml/c5/c5.py oof | select | freeze | validate
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import pathlib
import sys
import time

import numpy as np

ML = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ML / "c4"))
import c4  # noqa: E402

S, np_prob, audio_io, featlib = c4.S, c4.np_prob, c4.audio_io, c4.featlib
OUT = ML / "data" / "c5"
REP = ML / "reports"
CTX = 72
DIM = c4.DIM + CTX
N_HARD, HARD_MIN = 15000, 0.5


# ---------------------------------------------------------------- context (BMFEAT1 'finalize' over the patch frames)
def context(F: np.ndarray) -> np.ndarray:
    st = c4.patch_starts(len(F))
    if not len(st):
        return np.zeros((0, CTX), np.float32)
    idx = st[:, None] + np.arange(c4.WIN_P)[None, :]
    M = F[idx, :32].astype(np.float64)
    E = F[idx, 32].astype(np.float64)
    Hm = F[idx, 33].astype(np.float64)
    f0 = F[idx, 34].astype(np.float64)
    cen = F[idx, 35].astype(np.float64)
    n = float(c4.WIN_P)
    m = M.mean(axis=1)
    sd = np.sqrt(np.maximum((M ** 2).mean(axis=1) - m ** 2, 0))
    me = E.mean(axis=1)
    se = np.sqrt(np.maximum((E ** 2).mean(axis=1) - me ** 2, 0))
    voiced = (Hm > 0.6) & (E > -12.0)
    hi = (voiced & (f0 >= 250.0)).sum(axis=1) / n
    lo = (voiced & (f0 < 250.0) & (f0 > 0.0)).sum(axis=1) / n
    flux = np.abs(np.diff(M, axis=1)).mean(axis=2).sum(axis=1) / (n - 1.0)
    act = (E >= E.max(axis=1, keepdims=True) - 4.6051702).sum(axis=1) / n
    out = np.concatenate([m - m.mean(axis=1, keepdims=True), sd, me[:, None], se[:, None], hi[:, None], lo[:, None],
                          Hm.mean(axis=1)[:, None], flux[:, None], (cen.mean(axis=1) / 8000.0)[:, None], act[:, None]], axis=1)
    return out.astype(np.float32)


def features(F):
    return np.concatenate([c4.patches(F), context(F)], axis=1)


# ---------------------------------------------------------------- re-render -> context (verifies cached C4 patches)
def build_ctx(split: str, worker: int = 0, nworkers: int = 1) -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    items, bank_items = c4.B.items_for(split)
    items = [c for c in items if c["group"] not in c4.DEV_GROUPS]
    env_bank = [audio_io.load(str(c4.B.RAW / b["path"]), max_seconds=c4.B.MAX_SECONDS) for b in bank_items
                if b["group"] not in c4.DEV_GROUPS]
    t0 = time.time()
    with featlib.Extractor(frames=True) as exF:
        for ci in range(0, len(items), c4.CHUNK):
            if (ci // c4.CHUNK) % nworkers != worker:
                continue
            tag = f"{split}_{ci // c4.CHUNK:03d}"
            fn = OUT / f"{tag}_C.npy"
            if fn.exists():
                continue
            meta = np.load(c4.OUT / f"{tag}.npz")
            rend = json.loads(str(meta["rend"]))
            Pc = np.load(c4.OUT / f"{tag}_P.npy", mmap_mode="r")
            C, r_i, off, maxdiff = [], 0, 0, 0.0
            for c in items[ci:ci + c4.CHUNK]:
                seed = int(hashlib.sha256(f"{split}:{c['clip_id']}".encode()).hexdigest()[:8], 16)
                rng = np.random.default_rng(seed)
                x = audio_io.silence_clip(rng) if c["path"] is None else \
                    audio_io.load(str(c4.B.RAW / c["path"]), max_seconds=c4.B.MAX_SECONDS)
                for kind, mix, _, _ in c4.all_renditions(split, c, x, rng, env_bank):
                    F = exF(audio_io.to_pcm(mix))
                    st = c4.patch_starts(len(F))
                    if not len(st):
                        continue
                    r = rend[r_i]
                    if (r["clip_id"], r["kind"], r["npatch"]) != (c["clip_id"], kind, len(st)):
                        raise SystemExit(f"STOP: rendition mismatch in {tag}: {r} vs {c['clip_id']} {kind} {len(st)}")
                    P = c4.patches(F).astype(np.float16)
                    maxdiff = max(maxdiff, float(np.max(np.abs(P.astype(np.float32) - np.asarray(Pc[off:off + len(st)], np.float32)))))
                    C.append(context(F))
                    r_i += 1
                    off += len(st)
            if r_i != len(rend) or off != len(Pc) or maxdiff > 0.0:
                raise SystemExit(f"STOP: {tag} does not reproduce the cached C4 patches (renditions {r_i}/{len(rend)}, "
                                 f"patches {off}/{len(Pc)}, max diff {maxdiff})")
            np.save(fn, np.concatenate(C))
            print(f"{tag}: {r_i} renditions reproduced exactly, {off} patches, {time.time() - t0:.0f}s", flush=True)
    return 0


def load(split):
    d = c4.load(split)
    cs = []
    for (P, a, b), fn in zip(d["chunks"], sorted(c4.OUT.glob(f"{split}_[0-9][0-9][0-9].npz"))):
        C = np.load(OUT / (fn.stem + "_C.npy"), mmap_mode="r")
        assert len(C) == b - a
        cs.append(C)
    d["ctx"] = cs
    return d


def gather(d, idx):
    parts = []
    for (P, a, b), C in zip(d["chunks"], d["ctx"]):
        sel = idx[(idx >= a) & (idx < b)] - a
        if len(sel):
            parts.append(np.concatenate([np.asarray(P[sel], np.float32), np.asarray(C[sel], np.float32)], axis=1))
    return np.concatenate(parts) if parts else np.zeros((0, DIM), np.float32)


def predict_all(d, fn_prob, idx=None):
    out = np.full(len(d["y"]), np.nan, np.float32)
    for (P, a, b), C in zip(d["chunks"], d["ctx"]):
        rows = np.arange(a, b) if idx is None else idx[(idx >= a) & (idx < b)]
        for i in range(0, len(rows), 20000):
            r = rows[i:i + 20000] - a
            out[r + a] = fn_prob(np.concatenate([np.asarray(P[r], np.float32), np.asarray(C[r], np.float32)], axis=1))
    return out


# ---------------------------------------------------------------- training
def fit(X, y):
    """C4 recipe (select_c2.make_model(32, 0.01), global positive oversampling seed 182); in-place standardisation."""
    import warnings
    from sklearn.exceptions import ConvergenceWarning
    mean = X.mean(axis=0, dtype=np.float64).astype(np.float32)
    scale = X.std(axis=0, dtype=np.float64).astype(np.float32)
    scale[scale < 1e-6] = 1.0
    X -= mean
    X /= scale
    rng = np.random.default_rng(S.SEED)
    pos, neg = np.where(y == 1)[0], np.where(y == 0)[0]
    idx = np.concatenate([np.arange(len(y)), rng.choice(pos, size=max(0, len(neg) - len(pos)), replace=True)])
    m = S.make_model(c4.H, c4.ALPHA)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", ConvergenceWarning)
        m.fit(X[idx], y[idx])
    return m, mean, scale


def fit_rows(d, rows):
    return fit(gather(d, rows), d["y"][rows])


def half_of(rend):
    return np.array([int(hashlib.sha256(f"c5inner:{r['group']}".encode()).hexdigest(), 16) % 2 for r in rend])


def mine(d, mask_r):
    """Hard negatives from the fit's own training groups (mask_r per rendition); PROTOCOL item 2."""
    half = half_of(d["rend"])
    noncry_r = np.array([r["label"] != "cry" for r in d["rend"]])
    regular = set(c4.train_rows(d, mask_r).tolist())
    score = np.full(len(d["y"]), np.nan, np.float32)
    for j in (0, 1):
        m, mean, scale = fit_rows(d, c4.train_rows(d, mask_r & (half == j)))
        tgt = np.where((mask_r & (half != j) & noncry_r)[d["rid"]] & (d["y"] == 0))[0]
        score[tgt] = predict_all(d, lambda X: m.predict_proba((X - mean) / scale)[:, 1], tgt)[tgt]
    cand = np.where((score >= HARD_MIN) & ~np.isin(np.arange(len(score)), list(regular)))[0]
    cand = cand[np.lexsort((cand, -score[cand]))][:N_HARD]
    cat = np.array([r["category"] for r in d["rend"]])[d["rid"][cand]]
    comp = {k: int(v) for k, v in zip(*np.unique(cat, return_counts=True))}
    return np.sort(cand), {"n_scored": int(np.sum(~np.isnan(score))), "n_ge_0.5": int(np.sum(score >= HARD_MIN)),
                           "n_added": int(len(cand)), "top_categories": dict(sorted(comp.items(), key=lambda kv: -kv[1])[:12])}


def fit_full(d, mask_r):
    hard, comp = mine(d, mask_r)
    rows = np.union1d(c4.train_rows(d, mask_r), hard)
    m, mean, scale = fit_rows(d, rows)
    return m, mean, scale, rows, comp


def oof() -> int:
    d = load("train")
    fold = np.array([r["fold"] for r in d["rend"]])
    fn, fj = OUT / "oof.npz", REP / "c5_mining.json"
    p = np.load(fn)["p"] if fn.exists() else np.full(len(d["y"]), np.nan, np.float32)
    done = list(np.load(fn)["done"]) if fn.exists() else []
    mining = json.loads(fj.read_text()) if fj.exists() else {}
    for k in range(5):
        if k in done:
            continue
        t0 = time.time()
        m, mean, scale, rows, comp = fit_full(d, fold != k)
        te = np.where(fold[d["rid"]] == k)[0]
        p[te] = predict_all(d, lambda X: m.predict_proba((X - mean) / scale)[:, 1], te)[te]
        done.append(k)
        mining[f"fold{k}"] = dict(comp, rows=int(len(rows)), iters=int(m.n_iter_))
        np.savez(fn, p=p, done=np.array(done))
        fj.write_text(json.dumps(mining, indent=1) + "\n")
        print(f"c5 fold {k}: {len(rows)} rows ({comp['n_added']} hard), {m.n_iter_} iters, {time.time() - t0:.0f}s", flush=True)
    return 0


def select() -> int:
    d = load("train")
    p = np.load(OUT / "oof.npz")["p"]
    assert not np.isnan(p).any(), "OOF incomplete"
    rank = {r: i for i, r in enumerate(c4.RULES)}
    res = [dict(k=k, n=n, thr=thr, **c4.point(p, d["rid"], d["rend"], thr, k, n)) for (k, n) in c4.RULES for thr in c4.THRESHOLDS]
    chosen, tier = None, None
    for t, (fa_p, fa_c) in c4.CAPS.items():
        ok = [r for r in res if r["playback"]["fa_rate"] <= fa_p and r["clean"]["fa_rate"] <= fa_c
              and r["BQ"]["fa_rate"] <= 0.025 and r["silence"]["fp"] == 0]
        if ok:
            chosen = sorted(ok, key=lambda r: (-r["BQ"]["recall"], -r["playback"]["recall"], rank[(r["k"], r["n"])], -r["thr"]))[0]
            tier = t
            break
    out = {"protocol": "ml/c5/PROTOCOL.md", "tier": tier, "chosen": chosen,
           "grid": [{k_: r[k_] for k_ in ("k", "n", "thr")} | {"pb_recall": round(r["playback"]["recall"], 3),
                    "pb_fa": round(r["playback"]["fa_rate"], 4), "clean_fa": round(r["clean"]["fa_rate"], 4),
                    "BQ_recall": round(r["BQ"]["recall"], 3), "BQ_fa": round(r["BQ"]["fa_rate"], 4),
                    "silence_fp": r["silence"]["fp"]} for r in res]}
    (REP / "c5_selection.json").write_text(json.dumps(out, indent=1) + "\n")
    if chosen is None:
        print("no CV point within the caps: C5 FAILS; nothing frozen")
        return 1
    print("tier", tier, {k_: chosen[k_] for k_ in ("k", "n", "thr")},
          {kk: (chosen[kk]["tp"], chosen[kk]["tp"] + chosen[kk]["fn"], chosen[kk]["fp"], chosen[kk]["fp"] + chosen[kk]["tn"])
           for kk in ("playback", "clean", "B1", "B2", "B3", "BQ", "silence")})
    return 0


def freeze() -> int:
    if (REP / "c5_frozen.json").exists():
        raise SystemExit("already frozen")
    sel = json.loads((REP / "c5_selection.json").read_text())
    if sel["chosen"] is None:
        raise SystemExit("selection failed: nothing to freeze")
    d = load("train")
    m, mean, scale, rows, comp = fit_full(d, np.ones(len(d["rend"]), bool))
    p = c4.export(m, mean, scale)
    c = sel["chosen"]
    p.update(threshold=c["thr"], k=c["k"], n=c["n"], feature="C5 = C4 patch v1 + BMFEAT1 context (ml/c5/PROTOCOL.md)",
             inputs=DIM, training_rows=int(len(rows)), mining=comp)
    p["model_id"] = "cry-c5-" + hashlib.sha256(json.dumps(p, sort_keys=True).encode()).hexdigest()[:10]
    X = gather(d, rows[:20000])
    sk = m.predict_proba((X - mean) / scale)[:, 1]
    parity = float(np.max(np.abs(sk - np_prob(p, X))))
    raw = json.dumps(p).encode()
    (ML / "c5" / "model_c5.json").write_bytes(raw)
    fr = {"utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "model_id": p["model_id"],
          "model_sha256": hashlib.sha256(raw).hexdigest(), "rule": {"k": c["k"], "n": c["n"], "thr": c["thr"]},
          "tier": sel["tier"], "parity_max_abs": parity, "P1_pass": parity < 1e-4,
          "validation_report_existed": (REP / "c5_validation.json").exists(),
          "protocol_sha256": hashlib.sha256((ML / "c5" / "PROTOCOL.md").read_bytes()).hexdigest()}
    (REP / "c5_frozen.json").write_text(json.dumps(fr, indent=1) + "\n")
    print(json.dumps(fr, indent=1))
    return 0


def validate() -> int:
    path = REP / "c5_validation.json"
    if path.exists():
        raise SystemExit("c5_validation.json exists: validation is scored ONCE")
    fr = json.loads((REP / "c5_frozen.json").read_text())
    raw = (ML / "c5" / "model_c5.json").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == fr["model_sha256"], "model changed after freeze"
    model = json.loads(raw)
    base = json.loads((ML / "models" / "model.json").read_text())
    thr, k, n = model["threshold"], model["k"], model["n"]
    d = load("val")
    pc = predict_all(d, lambda X: np_prob(model, X))
    cand = c4.point(pc, d["rid"], d["rend"], thr, k, n)
    basem = c4.point(d["bprob"], d["brid"], d["rend"], *c4.BASE_RULE)
    V = {"V1_pooled_recall": cand["playback"]["recall"] > basem["playback"]["recall"],
         "V2_quiet_recall_B2": cand["B2"]["recall"] > basem["B2"]["recall"],
         "V2_quiet_recall_BQ": cand["BQ"]["recall"] > basem["BQ"]["recall"],
         "V3_playback_fa": cand["playback"]["fa_rate"] <= 0.025 and cand["playback"]["fa_rate"] <= basem["playback"]["fa_rate"],
         "V3_BQ_fa": cand["BQ"]["fa_rate"] <= 0.025, "V3_silence": cand["silence"]["fp"] == 0,
         "V4_clean": cand["clean"]["fa_rate"] <= 0.015 and cand["clean"]["precision"] >= basem["clean"]["precision"] - 0.02}
    import soundfile as sf
    trials = [json.loads(l) for l in (c4.SNAP_DIR / "trials.jsonl").read_text().splitlines() if l.strip()]
    snaps = []
    with featlib.Extractor(frames=True) as exF, featlib.Extractor() as exW:
        for t in trials:
            f = c4.SNAP_DIR / f"{t['snapshot']:02d}.wav"
            x, sr = sf.read(str(f), dtype="int16")
            assert sr == 16000
            pcs = np_prob(model, features(exF(x))).astype(float)
            W = exW(x)
            pb = np_prob(base, W).astype(float) if len(W) else np.zeros(0)
            lvl = t["digital_rms_dbfs"]
            snaps.append({"snapshot": t["snapshot"], "label": t["label"], "clip": t["clip"],
                          "level": "quiet" if lvl and float(lvl) < -30 else ("standard" if lvl else ""),
                          "wav_sha256": hashlib.sha256(f.read_bytes()).hexdigest(),
                          "c5_scores": [round(v, 4) for v in pcs], "c5_alert": S.fires(pcs, thr, k, n),
                          "base_scores": [round(v, 4) for v in pb], "base_alert": S.fires(pb, *c4.BASE_RULE)})

    def tally(key):
        q = [s for s in snaps if s["label"] == "cry" and s["level"] == "quiet"]
        st = [s for s in snaps if s["label"] == "cry" and s["level"] == "standard"]
        ctl = [s for s in snaps if s["label"] != "cry"]
        return {"quiet": [sum(s[key] for s in q), len(q)], "standard": [sum(s[key] for s in st), len(st)],
                "overall": [sum(s[key] for s in q + st), len(q + st)], "control_alerts": [sum(s[key] for s in ctl), len(ctl)]}
    dc, db = tally("c5_alert"), tally("base_alert")
    D = {"D1_controls_0": dc["control_alerts"][0] == 0, "D2_quiet_ge2": dc["quiet"][0] >= 2, "D3_overall_ge5": dc["overall"][0] >= 5}
    checks = {**V, **D, "P1_parity": fr["P1_pass"]}
    rep = {"note": "C5 scored ONCE after freeze (ml/c5/PROTOCOL.md). Sim val re-used; 12 HW-10 snapshots = development "
                   "evidence from one setup at ~30 cm, not an accuracy estimate.",
           "model_id": model["model_id"], "rule": {"k": k, "n": n, "thr": thr},
           "sim_val": {"candidate": cand, "baseline": basem}, "snapshots": {"candidate": dc, "baseline": db, "rows": snaps},
           "checks": checks, "cleared": all(checks.values())}
    path.write_text(json.dumps(rep, indent=1) + "\n")
    short = lambda m: {kk: (m[kk]["tp"], m[kk]["tp"] + m[kk]["fn"], m[kk]["fp"], m[kk]["fp"] + m[kk]["tn"])  # noqa: E731
                       for kk in ("playback", "B1", "B2", "B3", "BQ", "clean", "silence")}
    print("candidate (tp, cries, fp, noncry):", short(cand))
    print("baseline  (tp, cries, fp, noncry):", short(basem))
    print("snapshots candidate", dc, "baseline", db)
    print("checks", checks, "CLEARED" if rep["cleared"] else "NOT CLEARED")
    return 0


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "ctx":
        sys.exit(build_ctx(sys.argv[2], *(int(a) for a in sys.argv[3:5])))
    sys.exit({"oof": oof, "select": select, "freeze": freeze, "validate": validate}[cmd]())
