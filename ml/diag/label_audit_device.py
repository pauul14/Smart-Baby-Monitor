"""TRAINING-DATA label audit of board cry windows (no model, no scores, no data modified).

Question (Codex training_label_audit.json, 2026-11-21): HW-09 training captures label every CONTAINED cry-clip window
positive, while simulated training (c2/sim.cry_labels) and the HW-08 t30 salvage (diag/capture_alignment) exclude
windows more than 3 nats below the clip's loudest window. Are any board positives genuine silence / pauses (no cry
sound at all), as opposed to faint crying? Low level alone is NOT treated as "no cry".

Read: h9t30, h9t36 (all y = 1 windows) and t30 (kept positives) + their played source files. HW-09 validation blocks,
v30f, ambient development/holdout, the test split and the final playlist are NOT read.

Per window, the source-audio interval it can cover is the UNION over every admissible alignment:
  h9 (timed playback): window logged at host tau covers [tau-eps-1.040, tau-eps], eps in [0, 0.08]; acoustic start
     t_start + L with L in [0, max(0.15, slack + 0.25)], slack = (t_end - t_start) - clip duration
     (0.15 / 0.25 s are the capture tool's declared start/end latency bounds; the max() only widens the range).
  t30 (no playback timestamps): start p in the capture_alignment bound [p_lo, p_hi].
Source frames (32 ms, hop 16 ms, the clip exactly as played: audio_io.load, 16 kHz, <= 30 s):
  le    = log mean square (nats);  floor = 10th percentile of le over non-digital-silence frames of that clip
  harm  = max normalised autocorrelation for f0 150-1000 Hz
  cry-content frame = (harm > 0.6 and le > floor + 1.0)  [the firmware voicing gate constants]  or  le > floor + 3.0
Classes (decided before looking at any result):
  confirmed_no_cry : the whole union interval has NO cry-content frame (pause at background level, digital padding or
                     beyond the clip end) -> label not supported by the source under ANY alignment
  mostly_pause     : some alignment has < 25 % cry-content frames, but cry content exists -> keep (not confirmed)
  cry              : otherwise -> keep.  'faint' marks windows < clip max - 3 nats that still contain cry content.
Writes ml/reports/label_audit_device.json.
"""
from __future__ import annotations

import csv
import json
import pathlib
import sys

import numpy as np

ML = pathlib.Path(__file__).resolve().parents[1]
ROOT = ML.parent
sys.path.insert(0, str(ML))
sys.path.insert(0, str(ML / "diag"))
import audio_io  # noqa: E402
import capture_alignment as CA  # noqa: E402

FS, FR, HOP = 16000, 512, 256
EPS_MAX, SPAN, START_LAT, END_LAT = 0.08, 1.040, 0.15, 0.25
H9 = {"h9t30": ("20261121T0356Zh9t30", "playback_hw09_t30.csv"), "h9t36": ("20261121T0356Zh9t36", "playback_hw09_t36.csv")}
T30 = ("20261120T0708Zt30", "evidence/hardware/hw08_20261120T0708Z/serial.log", "ml/manifest/playback_train.csv")


def frames(x):
    n = max(0, (len(x) - FR) // HOP + 1)
    t = np.arange(n) * HOP / FS + FR / FS / 2                     # frame centre (s)
    le = np.empty(n)
    hm = np.empty(n)
    lags = np.arange(FS // 1000, FS // 150 + 1)
    for i in range(n):
        f = x[i * HOP: i * HOP + FR].astype(np.float64)
        e = np.mean(f * f)
        le[i] = np.log(e + 1e-12)
        if e < 1e-10:
            hm[i] = 0.0
            continue
        f = f - f.mean()
        r = np.correlate(f, f, "full")[FR - 1 + lags]                # sum f[n] f[n+k]  (exact, all lags at once)
        cs = np.r_[0.0, np.cumsum(f * f)]
        ea, eb = cs[FR - lags], cs[FR] - cs[lags]                     # energies of f[:-k] and f[k:]
        d = np.sqrt(ea * eb)
        hm[i] = float(np.max(np.where(d > 0, r / np.where(d > 0, d, 1.0), 0.0), initial=0.0))
    return t, le, hm


def clip_profile(path):
    x = audio_io.load(str(ML / "data" / "raw" / path), max_seconds=30)
    t, le, hm = frames(x)
    live = le > le.max() - 18.0                                   # excludes digital silence / padding
    floor = float(np.percentile(le[live], 10))
    cryf = ((hm > 0.6) & (le > floor + 1.0)) | (le > floor + 3.0)
    # loudest 1.04 s source window (dataset 3-nat reference), mean energy in nats
    w = int(SPAN * FS)
    cs = np.r_[0.0, np.cumsum(x.astype(np.float64) ** 2)]
    e = (cs[w:] - cs[:-w]) / w if len(x) >= w else np.array([np.mean(x ** 2)])
    return dict(dur=len(x) / FS, t=t, le=le, cry=cryf, floor=floor, peak=float(np.log(e.max() + 1e-12)), x=x)


def window_stats(P, lo_end, hi_end):
    """Source window = [end - SPAN, end] for every end in [lo_end, hi_end] (grid 16 ms)."""
    ends = np.arange(lo_end, hi_end + 1e-9, 0.016) if hi_end > lo_end else np.array([lo_end])
    fr, en = [], []
    w = int(SPAN * FS)
    for e_ in ends:
        a, b = e_ - SPAN, e_
        m = (P["t"] >= a) & (P["t"] <= b)
        n_total = max(1, int(round(SPAN * FS / HOP)))
        fr.append(float(P["cry"][m].sum()) / n_total)             # frames outside the clip count as no cry
        s0, s1 = max(0, int(a * FS)), max(0, min(len(P["x"]), int(b * FS)))
        seg = P["x"][s0:s1].astype(np.float64)
        en.append(np.log(np.sum(seg ** 2) / w + 1e-12))
    union = (P["t"] >= lo_end - SPAN) & (P["t"] <= hi_end)
    return {"union_s": [round(lo_end - SPAN, 3), round(hi_end, 3)], "cry_frames_in_union": int(P["cry"][union].sum()),
            "cry_frac_min": round(min(fr), 3), "cry_frac_max": round(max(fr), 3),
            "upper_energy_rel_peak_nats": round(max(en) - P["peak"], 3)}


def classify(s):
    if s["cry_frames_in_union"] == 0:
        return "confirmed_no_cry"
    return "mostly_pause" if s["cry_frac_min"] < 0.25 else "cry"


def audit_h9(tag, session, manifest):
    d = np.load(ML / "data" / "device" / session / "features.npz")
    man = {r["clip_id"]: r for r in csv.DictReader(open(ML / "manifest" / manifest, encoding="utf-8"))}
    ck = {str(np.load(f)["clip"]): np.load(f) for f in sorted((ML / "data" / "device" / session / "clips").glob("*.npz"))}
    out = []
    for cid in dict.fromkeys(d["clip"].tolist()):
        idx = np.where((d["clip"] == cid) & (d["y"] == 1))[0]
        if not len(idx):
            continue
        P = clip_profile(man[cid]["path"])
        c = ck[cid]
        slack = float(c["t_end"] - c["t_start"]) - P["dur"]
        l_max = max(START_LAT, slack + END_LAT)
        for i in idx:
            tr = float(d["tau_rel"][i])
            s = window_stats(P, tr - EPS_MAX - l_max, tr)
            s.update(block=tag, clip=cid, window=int(d["window"][i]), slack_s=round(slack, 3), L_max_s=round(l_max, 3))
            out.append(s)
    return out


def audit_t30():
    session, log, manifest = T30
    d = np.load(ML / "data" / "device" / session / "features_aligned.npz")
    tau = CA.window_times(ROOT / log)
    man = {r["clip_id"]: r for r in csv.DictReader(open(ROOT / manifest, encoding="utf-8"))}
    out = []
    for cid in dict.fromkeys(d["clip"].tolist()):
        allw = np.where(d["clip"] == cid)[0]
        idx = np.where((d["clip"] == cid) & (d["y"] == 1) & d["keep"])[0]
        if not len(idx):
            continue
        P = clip_profile(man[cid]["path"])
        ws = d["window"][allw]
        p_lo, p_hi = CA.bound_start(tau, int(ws.min()), int(ws.max()), P["dur"])
        for i in idx:
            t = tau[int(d["window"][i])]
            s = window_stats(P, t - EPS_MAX - p_hi, t - p_lo)
            s.update(block="t30", clip=cid, window=int(d["window"][i]), start_uncertainty_s=round(p_hi - p_lo, 3))
            out.append(s)
    return out


def main() -> int:
    rows = [r for tag, (s, m) in H9.items() for r in audit_h9(tag, s, m)] + audit_t30()
    for r in rows:
        r["class"] = classify(r)
        r["faint"] = r["upper_energy_rel_peak_nats"] < -3.0 and r["class"] != "confirmed_no_cry"
    codex = json.loads(pathlib.Path(sys.argv[1]).read_text()) if len(sys.argv) > 1 else None
    flagged = {(c["clip"], q["window"]) for c in codex["clips"] for q in c["quiet_positive_windows_under_full_latency_union"]} if codex else set()
    summ = {}
    for b in ("h9t30", "h9t36", "t30"):
        rb = [r for r in rows if r["block"] == b]
        summ[b] = {"positives": len(rb), **{k: sum(r["class"] == k for r in rb) for k in ("confirmed_no_cry", "mostly_pause", "cry")},
                   "faint_but_cry_content": sum(r["faint"] for r in rb)}
    rep = {"rule": __doc__.split("Classes")[0].split("Per window,")[1].strip(), "summary": summ,
           "codex_flagged": [{k: r[k] for k in ("block", "clip", "window", "class", "faint", "cry_frames_in_union", "cry_frac_min",
                                                 "cry_frac_max", "upper_energy_rel_peak_nats", "union_s")}
                             for r in rows if (r["clip"], r["window"]) in flagged],
           "confirmed_no_cry": [r for r in rows if r["class"] == "confirmed_no_cry"],
           "mostly_pause": [r for r in rows if r["class"] == "mostly_pause"], "windows": rows}
    (ML / "reports" / "label_audit_device.json").write_text(json.dumps(rep, indent=1, default=lambda o: o.item()) + "\n")
    print(json.dumps({k: rep[k] for k in ("summary", "codex_flagged")}, indent=1, default=lambda o: o.item()))
    for r in rep["confirmed_no_cry"] + rep["mostly_pause"]:
        print(r["class"], r["block"], r["clip"][:40], r["window"], r["cry_frac_min"], r["cry_frac_max"], r["upper_energy_rel_peak_nats"], r["union_s"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
