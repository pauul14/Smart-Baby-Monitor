"""Candidate C4: short-time spectral patches from the firmware frame front end. Protocol: ml/c4/PROTOCOL.md
(hash ml/reports/c4_protocol_declared.json).

  python ml/c4/c4.py build train|val [worker nworkers]   renditions -> frames (feat_cli --frames) -> patches (chunks)
  python ml/c4/c4.py oof                                  5-fold group CV on train (resumable per fold)
  python ml/c4/c4.py select                               rule point from out-of-fold predictions (train only)
  python ml/c4/c4.py freeze                               final fit, model JSON + hash, parity P1; BEFORE any check
  python ml/c4/c4.py validate                             ONCE: sim val vs frozen baseline + 12 HW-10 dev snapshots

Never read: test split, final playlists, HW-09 validation blocks, reserved ambient holdout, HW-07 outcomes.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import pathlib
import sys
import time

import numpy as np
from scipy import signal

ML = pathlib.Path(__file__).resolve().parents[1]
ROOT = ML.parent
sys.path.insert(0, str(ML))
sys.path.insert(0, str(ML / "c2"))
import audio_io  # noqa: E402
import build as B  # noqa: E402  (ml/c2/build.py: items, renditions, seeds; BMFEAT1 featlib)
import featlib  # noqa: E402
import select_c2 as S  # noqa: E402
import sim  # noqa: E402
from test_model_parity_helper import prob as np_prob  # noqa: E402

OUT = ML / "data" / "c4"
REP = ML / "reports"
CHUNK = 100
HOP_P, WIN_P, POOL = 16, 64, 4
DIM = 16 * 32 + 16 + 32 + 2
H, ALPHA = 32, 0.01
DEV_GROUPS = {"dac:03addcfb-354e-416d-bf32-260cf47f7060", "dac:2294e2b2-8e36-4da6-a898-b947cb9446ab",
              "dac:7a864194-4b6b-4850-abbf-0c2a8170107b", "dac:2ee636fb-bd76-4118-a0ef-82fafc32301f",
              "esc50:109759", "esc50:34119"}
BQ = dict(level_db=(-62, -56), floor_db=(-56, -52))
N_AUGQ = {"cry": 2, "noncry": 1, "silence": 1}
PLAYBACK = ("B1", "B2", "B3")
RULES = [(3, 5), (2, 3), (2, 4), (1, 1)]
THRESHOLDS = [round(t, 2) for t in np.arange(0.30, 0.951, 0.05)] + [0.97, 0.98, 0.99]
CAPS = {"primary": (0.012, 0.008), "fallback": (0.025, 0.015)}
SNAP_DIR = pathlib.Path(r"C:\Users\John Paul\Documents\ChatGPT\JP\output\bca182_pcm_snapshot_r2_20261126\capture")
BASE_RULE = (0.94, 2, 3)


# ---------------------------------------------------------------- features + labels
def patch_starts(nf: int) -> np.ndarray:
    return np.arange(0, nf - WIN_P + 1, HOP_P) if nf >= WIN_P else np.zeros(0, int)


def patches(F: np.ndarray) -> np.ndarray:
    """F: frames (nf, 36) = 32 log-mel, log_e, harm, f0, centroid -> (P, 562) float32."""
    st = patch_starts(len(F))
    if not len(st):
        return np.zeros((0, DIM), np.float32)
    idx = st[:, None] + np.arange(WIN_P)[None, :]
    M = F[idx, :32].astype(np.float32)                                  # (P, 64, 32)
    E = F[idx, 32].astype(np.float32)
    Hm = F[idx, 33].astype(np.float32)
    ref = np.sort(M, axis=1)[:, 12, :]                                  # 13th smallest per band
    R = (M - ref[:, None, :]).reshape(len(st), WIN_P // POOL, POOL, 32).mean(axis=2)
    Hp = Hm.reshape(len(st), WIN_P // POOL, POOL).mean(axis=2)
    bm = M.mean(axis=1)
    env = bm - bm.mean(axis=1, keepdims=True)
    Es = np.sort(E, axis=1)
    e_hi = Es[:, 57]
    out = np.concatenate([R.reshape(len(st), -1), Hp, env, e_hi[:, None], (e_hi - Es[:, 6])[:, None]], axis=1)
    return out.astype(np.float32)


def _seg_energy(x: np.ndarray, st: np.ndarray) -> np.ndarray:
    cs = np.r_[0.0, np.cumsum(x.astype(np.float64) ** 2)]
    a = np.minimum(st * 256, len(x))
    b = np.minimum(st * 256 + sim.WIN_SPAN, len(x))
    return (cs[b] - cs[a]) / sim.WIN_SPAN + 1e-20


def cry_labels(sig, noise, st):
    """sim.cry_labels with audibility in 250-4000 Hz (PROTOCOL 'Patch labels')."""
    es = _seg_energy(sig, st)
    loud = np.log(es) >= np.log(es.max()) - 3.0
    if noise is None:
        lab = np.where(loud, 1, -1).astype(np.int8)
    else:
        bp = signal.butter(2, [250, 4000], btype="bandpass", fs=sim.FS, output="sos")
        esb = _seg_energy(signal.sosfilt(bp, sig.astype(np.float64)), st)
        enb = _seg_energy(signal.sosfilt(bp, noise.astype(np.float64)), st)
        audible = 10 * np.log10(esb / enb) >= -3.0
        lab = np.where(loud & audible, 1, -1).astype(np.int8)
    lab[es < es.max() * 1e-4] = 0
    return lab


# ---------------------------------------------------------------- build
def all_renditions(split, c, x, rng, env_bank):
    yield from B.renditions(split, c, x, rng, env_bank)              # identical to ml/c2/build.py (same rng stream)
    yield ("BQ",) + sim.render(x, rng, **BQ)
    if split == "train":
        kind = "silence" if c["source"] == "synthetic" else c["label"]
        for j in range(N_AUGQ[kind]):
            yield (f"augq{j}",) + sim.render(x, rng, **BQ)


def build(split: str, worker: int = 0, nworkers: int = 1) -> int:
    assert split in ("train", "val")
    OUT.mkdir(parents=True, exist_ok=True)
    items, bank_items = B.items_for(split)
    items = [c for c in items if c["group"] not in DEV_GROUPS]
    env_bank = [audio_io.load(str(B.RAW / b["path"]), max_seconds=B.MAX_SECONDS) for b in bank_items
                if b["group"] not in DEV_GROUPS]
    base = json.loads((ML / "models" / "model.json").read_text())
    print(split, "clips", len(items), "env bank", len(env_bank), flush=True)
    t0 = time.time()
    with featlib.Extractor(frames=True) as exF, featlib.Extractor() as exW:
        for ci in range(0, len(items), CHUNK):
            if (ci // CHUNK) % nworkers != worker:
                continue
            fn = OUT / f"{split}_{ci // CHUNK:03d}.npz"
            if fn.exists():
                continue
            P, Y, R, rend, BP, BR = [], [], [], [], [], []
            for c in items[ci:ci + CHUNK]:
                seed = int(hashlib.sha256(f"{split}:{c['clip_id']}".encode()).hexdigest()[:8], 16)
                rng = np.random.default_rng(seed)
                try:
                    x = audio_io.silence_clip(rng) if c["path"] is None else \
                        audio_io.load(str(B.RAW / c["path"]), max_seconds=B.MAX_SECONDS)
                except Exception as e:  # noqa: BLE001
                    print("skip", c["clip_id"], e)
                    continue
                for kind, mix, sig_c, noise_c in all_renditions(split, c, x, rng, env_bank):
                    pcm = audio_io.to_pcm(mix)
                    F = exF(pcm)
                    st = patch_starts(len(F))
                    if not len(st):
                        continue
                    if c["label"] != "cry":
                        y = np.zeros(len(st), np.int8)
                    else:
                        y = cry_labels(sig_c, noise_c, st)
                    rid = len(rend)
                    rend.append({"clip_id": c["clip_id"], "group": c["group"], "label": c["label"],
                                 "category": c["category"], "source": c["source"], "fold": B.fold_of(c["group"]),
                                 "kind": kind, "seconds": round(len(mix) / sim.FS, 2), "npatch": int(len(st))})
                    P.append(patches(F).astype(np.float16))
                    Y.append(y)
                    R.append(np.full(len(st), rid, np.int32))
                    if split == "val":                                 # frozen baseline on the IDENTICAL rendition
                        W = exW(pcm)
                        BP.append(np_prob(base, W).astype(np.float32) if len(W) else np.zeros(0, np.float32))
                        BR.append(np.full(len(W), rid, np.int32))
            extra = {"bprob": np.concatenate(BP), "brid": np.concatenate(BR)} if split == "val" else {}
            np.save(OUT / f"{split}_{ci // CHUNK:03d}_P.npy", np.concatenate(P))      # float16, memory-mapped later
            np.savez_compressed(fn, y=np.concatenate(Y), rid=np.concatenate(R), rend=np.array(json.dumps(rend)), **extra)
            print(f"{split} chunk {ci // CHUNK}: {len(rend)} renditions, {sum(len(a) for a in Y)} patches, "
                  f"{time.time() - t0:.0f}s", flush=True)
    return 0


def load(split):
    """Metadata of all chunks (rid made global) + memory-mapped float16 patch arrays per chunk."""
    Y, R, rend, BP, BR, chunks = [], [], [], [], [], []
    off = 0
    for fn in sorted(OUT.glob(f"{split}_[0-9][0-9][0-9].npz")):
        d = np.load(fn)
        r = json.loads(str(d["rend"]))
        Y.append(d["y"]); R.append(d["rid"] + len(rend))
        if "bprob" in d.files:
            BP.append(d["bprob"]); BR.append(d["brid"] + len(rend))
        P = np.load(fn.with_name(fn.stem + "_P.npy"), mmap_mode="r")
        assert len(P) == len(d["y"])
        chunks.append((P, off, off + len(P)))
        off += len(P)
        rend += r
    out = {"y": np.concatenate(Y).astype(int), "rid": np.concatenate(R), "rend": rend, "chunks": chunks}
    if BP:
        out.update(bprob=np.concatenate(BP), brid=np.concatenate(BR))
    return out


def gather(d, idx):
    """Rows idx (sorted global indices) as float32."""
    parts = []
    for P, a, b in d["chunks"]:
        sel = idx[(idx >= a) & (idx < b)] - a
        if len(sel):
            parts.append(np.asarray(P[sel], np.float32))
    return np.concatenate(parts) if parts else np.zeros((0, DIM), np.float32)


def predict_all(d, fn_prob, idx=None):
    """fn_prob(X float32) on every row (or rows idx), chunk by chunk."""
    n = len(d["y"])
    out = np.full(n, np.nan, np.float32)
    for P, a, b in d["chunks"]:
        rows = np.arange(a, b) if idx is None else idx[(idx >= a) & (idx < b)]
        for i in range(0, len(rows), 20000):
            r = rows[i:i + 20000]
            out[r] = fn_prob(np.asarray(P[r - a], np.float32))
    return out


# ---------------------------------------------------------------- training
def train_rows(d, mask_r):
    """Row subsampling declared in PROTOCOL (memory): label 1 every 3rd, label 0 every 8th, -1 never."""
    rid = d["rid"]
    pidx = np.arange(len(rid)) - np.searchsorted(rid, rid)              # patch index within rendition
    ph = pidx + rid
    keep = mask_r[rid] & (((d["y"] == 1) & (ph % 3 == 0)) | ((d["y"] == 0) & (ph % 8 == 0)))
    return np.where(keep)[0]


def fit(X, y):
    """select_c2.fit in float32 (same standardisation, global positive oversampling seed 182, same model)."""
    import warnings
    from sklearn.exceptions import ConvergenceWarning
    mean = X.mean(axis=0, dtype=np.float64).astype(np.float32)
    scale = X.std(axis=0, dtype=np.float64).astype(np.float32)
    scale[scale < 1e-6] = 1.0
    Z = (X - mean) / scale
    rng = np.random.default_rng(S.SEED)
    pos, neg = np.where(y == 1)[0], np.where(y == 0)[0]
    idx = np.concatenate([np.arange(len(y)), rng.choice(pos, size=max(0, len(neg) - len(pos)), replace=True)])
    m = S.make_model(H, ALPHA)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", ConvergenceWarning)
        m.fit(Z[idx], y[idx])
    return m, mean, scale


def oof() -> int:
    d = load("train")
    fold = np.array([r["fold"] for r in d["rend"]])
    fn = OUT / "oof.npz"
    p = np.load(fn)["p"] if fn.exists() else np.full(len(d["y"]), np.nan, np.float32)
    done = list(np.load(fn)["done"]) if fn.exists() else []
    for k in range(5):
        if k in done:
            continue
        t0 = time.time()
        rows = train_rows(d, fold != k)
        m, mean, scale = fit(gather(d, rows), d["y"][rows])
        te = np.where(fold[d["rid"]] == k)[0]
        p[te] = predict_all(d, lambda X: m.predict_proba((X - mean) / scale)[:, 1], te)[te]
        done.append(k)
        np.savez(fn, p=p, done=np.array(done))
        print(f"c4 fold {k}: {len(rows)} rows, {m.n_iter_} iters, {time.time() - t0:.0f}s", flush=True)
    return 0


# ---------------------------------------------------------------- rule metrics
def metrics(p, rid, rend, kinds, thr, k, n, cat=None):
    sub = [dict(r, kind=r["kind"] if (cat is None or (r["category"] == cat)) else "_") for r in rend]
    return S.rule_metrics(p, rid, sub, kinds, thr, k, n)


def point(p, rid, rend, thr, k, n):
    return {"playback": metrics(p, rid, rend, PLAYBACK, thr, k, n), "clean": metrics(p, rid, rend, ("B0",), thr, k, n),
            "B1": metrics(p, rid, rend, ("B1",), thr, k, n), "B2": metrics(p, rid, rend, ("B2",), thr, k, n),
            "B3": metrics(p, rid, rend, ("B3",), thr, k, n), "BQ": metrics(p, rid, rend, ("BQ",), thr, k, n),
            "silence": metrics(p, rid, rend, PLAYBACK + ("BQ",), thr, k, n, cat="silence")}


def select() -> int:
    d = load("train")
    p = np.load(OUT / "oof.npz")["p"]
    assert not np.isnan(p).any(), "OOF incomplete"
    rank = {r: i for i, r in enumerate(RULES)}
    res = []
    for (k, n) in RULES:
        for thr in THRESHOLDS:
            res.append(dict(k=k, n=n, thr=thr, **point(p, d["rid"], d["rend"], thr, k, n)))
    chosen, tier = None, None
    for t, (fa_p, fa_c) in CAPS.items():
        ok = [r for r in res if r["playback"]["fa_rate"] <= fa_p and r["clean"]["fa_rate"] <= fa_c
              and r["BQ"]["fa_rate"] <= 0.025 and r["silence"]["fp"] == 0]
        if ok:
            chosen = sorted(ok, key=lambda r: (-r["playback"]["recall"], rank[(r["k"], r["n"])], -r["thr"]))[0]
            tier = t
            break
    out = {"protocol": "ml/c4/PROTOCOL.md", "tier": tier, "chosen": chosen, "n_points": len(res),
           "grid": [{k_: r[k_] for k_ in ("k", "n", "thr")} | {"pb_recall": round(r["playback"]["recall"], 3),
                    "pb_fa": round(r["playback"]["fa_rate"], 4), "clean_fa": round(r["clean"]["fa_rate"], 4),
                    "BQ_recall": round(r["BQ"]["recall"], 3), "BQ_fa": round(r["BQ"]["fa_rate"], 4),
                    "silence_fp": r["silence"]["fp"]} for r in res]}
    (REP / "c4_selection.json").write_text(json.dumps(out, indent=1) + "\n")
    if chosen is None:
        print("no CV point within the caps: C4 FAILS; nothing frozen")
        return 1
    print("tier", tier, {k_: chosen[k_] for k_ in ("k", "n", "thr")},
          {kk: (round(chosen[kk]["recall"], 3), round(chosen[kk]["fa_rate"], 4)) for kk in
           ("playback", "clean", "B1", "B2", "B3", "BQ", "silence")})
    return 0


# ---------------------------------------------------------------- freeze
def export(m, mean, scale):
    return {"mean": mean.tolist(), "scale": scale.tolist(), "W1": m.coefs_[0].T.tolist(), "b1": m.intercepts_[0].tolist(),
            "w2": m.coefs_[1][:, 0].tolist(), "b2": float(m.intercepts_[1][0]), "hidden": H}


def freeze() -> int:
    if (REP / "c4_frozen.json").exists():
        raise SystemExit("already frozen")
    sel = json.loads((REP / "c4_selection.json").read_text())
    if sel["chosen"] is None:
        raise SystemExit("selection failed: nothing to freeze")
    d = load("train")
    rows = train_rows(d, np.ones(len(d["rend"]), bool))
    X = gather(d, rows)
    m, mean, scale = fit(X, d["y"][rows])
    p = export(m, mean, scale)
    c = sel["chosen"]
    p.update(threshold=c["thr"], k=c["k"], n=c["n"], feature="C4 patch v1 (ml/c4/PROTOCOL.md)", inputs=DIM,
             frame_front_end="src/audio/features.c bm_feat_frame_logmel (unchanged)", training_rows=int(len(rows)))
    p["model_id"] = "cry-c4-" + hashlib.sha256(json.dumps(p, sort_keys=True).encode()).hexdigest()[:10]
    sk = m.predict_proba((X[:20000] - mean) / scale)[:, 1]
    npf = np_prob(p, X[:20000])
    parity = float(np.max(np.abs(sk - npf)))
    raw = json.dumps(p).encode()
    (ML / "c4" / "model_c4.json").write_bytes(raw)
    fr = {"utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "model_id": p["model_id"],
          "model_sha256": hashlib.sha256(raw).hexdigest(), "rule": {"k": c["k"], "n": c["n"], "thr": c["thr"]},
          "tier": sel["tier"], "parity_max_abs": parity, "P1_pass": parity < 1e-4,
          "validation_report_existed": (REP / "c4_validation.json").exists(),
          "protocol_sha256": hashlib.sha256((ML / "c4" / "PROTOCOL.md").read_bytes()).hexdigest()}
    (REP / "c4_frozen.json").write_text(json.dumps(fr, indent=1) + "\n")
    print(json.dumps(fr, indent=1))
    return 0


# ---------------------------------------------------------------- validate (ONCE)
def snapshots(model, exF, exW, base):
    trials = [json.loads(l) for l in (SNAP_DIR / "trials.jsonl").read_text().splitlines() if l.strip()]
    import soundfile as sf
    rows = []
    for t in trials:
        f = SNAP_DIR / f"{t['snapshot']:02d}.wav"
        x, sr = sf.read(str(f), dtype="int16")
        assert sr == 16000
        F = exF(x)
        pc = np_prob(model, patches(F)).astype(float)
        W = exW(x)
        pb = np_prob(base, W).astype(float) if len(W) else np.zeros(0)
        lvl = t["digital_rms_dbfs"]
        level = "quiet" if lvl and float(lvl) < -30 else ("standard" if lvl else "")
        rows.append({"snapshot": t["snapshot"], "label": t["label"], "level": level, "clip": t["clip"],
                     "wav_sha256": hashlib.sha256(f.read_bytes()).hexdigest(),
                     "c4_scores": [round(v, 4) for v in pc], "c4_alert": S.fires(pc, model["threshold"], model["k"], model["n"]),
                     "base_scores": [round(v, 4) for v in pb], "base_alert": S.fires(pb, *BASE_RULE)})
    return rows


def validate() -> int:
    path = REP / "c4_validation.json"
    if path.exists():
        raise SystemExit("c4_validation.json exists: validation is scored ONCE")
    fr = json.loads((REP / "c4_frozen.json").read_text())
    raw = (ML / "c4" / "model_c4.json").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == fr["model_sha256"], "model changed after freeze"
    model = json.loads(raw)
    base = json.loads((ML / "models" / "model.json").read_text())
    thr, k, n = model["threshold"], model["k"], model["n"]
    d = load("val")
    pc = predict_all(d, lambda X: np_prob(model, X))
    cand = point(pc, d["rid"], d["rend"], thr, k, n)
    bt, bk, bn = BASE_RULE
    basem = point(d["bprob"], d["brid"], d["rend"], bt, bk, bn)
    V = {"V1_pooled_recall": cand["playback"]["recall"] > basem["playback"]["recall"],
         "V2_quiet_recall_B2": cand["B2"]["recall"] > basem["B2"]["recall"],
         "V2_quiet_recall_BQ": cand["BQ"]["recall"] > basem["BQ"]["recall"],
         "V3_playback_fa": cand["playback"]["fa_rate"] <= 0.025 and cand["playback"]["fa_rate"] <= basem["playback"]["fa_rate"],
         "V3_BQ_fa": cand["BQ"]["fa_rate"] <= 0.025, "V3_silence": cand["silence"]["fp"] == 0,
         "V4_clean": cand["clean"]["fa_rate"] <= 0.015 and cand["clean"]["precision"] >= basem["clean"]["precision"] - 0.02}
    with featlib.Extractor(frames=True) as exF, featlib.Extractor() as exW:
        snaps = snapshots(model, exF, exW, base)

    def tally(key):
        g = lambda f: [s for s in snaps if f(s)]  # noqa: E731
        q = g(lambda s: s["label"] == "cry" and s["level"] == "quiet")
        st = g(lambda s: s["label"] == "cry" and s["level"] == "standard")
        ctl = g(lambda s: s["label"] != "cry")
        return {"quiet": [sum(s[key] for s in q), len(q)], "standard": [sum(s[key] for s in st), len(st)],
                "overall": [sum(s[key] for s in q + st), len(q + st)], "control_alerts": [sum(s[key] for s in ctl), len(ctl)]}
    dc, db = tally("c4_alert"), tally("base_alert")
    D = {"D1_controls_0": dc["control_alerts"][0] == 0, "D2_quiet_ge2": dc["quiet"][0] >= 2, "D3_overall_ge5": dc["overall"][0] >= 5}
    checks = {**V, **D, "P1_parity": fr["P1_pass"]}
    rep = {"note": "C4 scored ONCE after freeze (ml/c4/PROTOCOL.md). Sim val re-used (seen by earlier candidates); "
                   "12 HW-10 snapshots = development evidence from one setup at ~30 cm, not an accuracy estimate.",
           "model_id": model["model_id"], "rule": {"k": k, "n": n, "thr": thr}, "baseline_rule": dict(zip(("thr", "k", "n"), BASE_RULE)),
           "sim_val": {"candidate": cand, "baseline": basem}, "snapshots": {"candidate": dc, "baseline": db, "rows": snaps},
           "checks": checks, "cleared": all(checks.values())}
    path.write_text(json.dumps(rep, indent=1) + "\n")
    short = lambda m: {kk: (m[kk]["tp"], m[kk]["tp"] + m[kk]["fn"], m[kk]["fp"], m[kk]["fp"] + m[kk]["tn"]) for kk in  # noqa: E731
                       ("playback", "B1", "B2", "B3", "BQ", "clean")}
    print("candidate (tp, cries, fp, noncry):", short(cand))
    print("baseline  (tp, cries, fp, noncry):", short(basem))
    print("snapshots candidate", dc, "baseline", db)
    print("checks", checks, "CLEARED" if rep["cleared"] else "NOT CLEARED")
    return 0


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "build":
        sys.exit(build(sys.argv[2], *(int(a) for a in sys.argv[3:5])))
    sys.exit({"oof": oof, "select": select, "freeze": freeze, "validate": validate}[cmd]())
