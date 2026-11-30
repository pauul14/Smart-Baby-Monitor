"""Room-noise robustness DIAGNOSIS of C3D with the HW-08 ambient package (Codex; nap interval 08:00-10:04:30Z).
Uses ambient train + development_validation ONLY; the reserved ambient holdout is never opened here.
C3D's recorded results are not changed (this is a separate post-hoc diagnostic).

1. C3D (frozen model_c3d.json) on the continuous ambient streams: alarm episodes per hour (3-of-5 @ 0.90, counted
   as rising edges of the rule state within each contiguous time block).
2. Attribution: replace one feature group of every ambient-train window by the median of the t30 room-tone (silence)
   windows (which C3D scored low) and recount; plus a level sweep of feature [64].
3. Weighting: refit the C3D recipe (sim + t30 windows x w, no ambient) for w in {0, 10, 40} and measure ambient
   alarms/hour and t30 cry-window score levels (in-sample; descriptive).
Writes ml/reports/ambient_diag.json.
"""
from __future__ import annotations

import json
import pathlib
import sys

import numpy as np

ML = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ML))
sys.path.insert(0, str(ML / "c2"))
import c3d  # noqa: E402
from test_model_parity_helper import prob  # noqa: E402

AMB = pathlib.Path(r"C:\Users\John Paul\Documents\ChatGPT\JP\output\hw08_ambient_reuse")
GROUPS = {"shape_0_31": list(range(0, 32)), "band_std_32_63": list(range(32, 64)), "level_64": [64],
          "level_std_65": [65], "voiced_66_67": [66, 67], "harmonicity_68": [68], "flux_centroid_activity_69_71": [69, 70, 71]}


def ambient(name):
    d = np.load(AMB / f"{name}.npz", allow_pickle=False)
    o = np.argsort(d["window_id"], kind="stable")
    return d["X"][o].astype(np.float64), d["group"][o]


def episodes(p, g, thr=0.9, k=3, n=5):
    tot = 0
    for b in dict.fromkeys(g.tolist()):
        q = p[g == b]
        on = np.convolve((q >= thr).astype(int), np.ones(n, int))[: len(q)] >= k
        tot += int(on[0]) + int((~on[:-1] & on[1:]).sum())
    return tot


def stream_stats(p, g):
    e = episodes(p, g)
    h = len(p) * 1.024 / 3600
    return {"windows": int(len(p)), "frac_p_ge_0.9": round(float((p >= 0.9).mean()), 4), "episodes": e,
            "per_hour": round(e / h, 2)}


def main() -> int:
    M = json.loads((ML / "c2" / "model_c3d.json").read_text())
    Xa, ga = ambient("train")
    Xd, gd = ambient("development_validation")
    dt = c3d.device(c3d.T30)
    sil = np.concatenate([np.arange(t["start"], t["end"]) for t in dt["trials"] if t["clip"].startswith("silence:")])
    ref = np.median(dt["X"][sil], axis=0)
    rep = {"note": "diagnostic only; reserved holdout not opened; C3D results unchanged",
           "c3d": {"ambient_train": stream_stats(prob(M, Xa), ga), "ambient_dev": stream_stats(prob(M, Xd), gd)}}
    p = prob(M, Xa)
    rep["c3d"]["per_block_train"] = {b: {"level_median": round(float(np.median(Xa[ga == b, 64])), 3),
                                         "harm_median": round(float(np.median(Xa[ga == b, 68])), 3),
                                         **stream_stats(p[ga == b], ga[ga == b])} for b in dict.fromkeys(ga.tolist())}
    att = {}
    for nm, ix in GROUPS.items():
        Xc = Xa.copy()
        Xc[:, ix] = ref[ix]
        att[nm] = stream_stats(prob(M, Xc), ga)
    rep["c3d"]["replace_group_by_t30_roomtone_median"] = att
    rep["c3d"]["level_sweep_frac_p_ge_0.9"] = {}
    for v in (-15.0, -14.5, -14.27, -14.0, -13.5, -13.0, -12.0):
        Xc = Xa.copy()
        Xc[:, 64] = v
        rep["c3d"]["level_sweep_frac_p_ge_0.9"][str(v)] = round(float((prob(M, Xc) >= 0.9).mean()), 4)
    # weighting: refit the C3D recipe without ambient
    Xs, ys, _, _ = c3d.sim("train")
    cryw = (dt["y"] == 1) & dt["keep"]
    rep["weighting"] = {}
    for w in (0, 10, 40):
        Xt, yt = c3d.train_rows(Xs, ys, ys >= 0, dt, np.ones(len(dt["y"]), bool), w)
        m, mean, scale = c3d.S.fit(Xt, yt, c3d.H, c3d.ALPHA)
        pa, pd_ = c3d.S.predict(m, mean, scale, Xa), c3d.S.predict(m, mean, scale, Xd)
        pc = c3d.S.predict(m, mean, scale, dt["X"][cryw])
        rep["weighting"][f"w{w}"] = {"ambient_train": stream_stats(pa, ga), "ambient_dev": stream_stats(pd_, gd),
                                     "t30_cry_windows_frac_p_ge_0.9_in_sample": round(float((pc >= 0.9).mean()), 3)}
        print(w, rep["weighting"][f"w{w}"], flush=True)
    (ML / "reports" / "ambient_diag.json").write_text(json.dumps(rep, indent=1) + "\n")
    print(json.dumps({k: v for k, v in rep["c3d"].items() if k != "per_block_train"}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
