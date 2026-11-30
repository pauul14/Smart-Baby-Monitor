"""Capture-label alignment audit + salvage for tools/hw/capture_training.py sessions recorded BEFORE per-clip
playback timestamps were logged (HW-08 t30). Original features.npz and serial.log are never modified.

Problem: the tool kept #FEAT windows logged from (start mark + 0.3 s) to (playback end + 1.2 s); edge windows can be
partly outside the clip. Playback start p was not logged, so it is BOUNDED from verified log timestamps:
  front: the first kept window w_f satisfies tau[w_f - 1] < before + 0.3 <= tau[w_f], and p = before + delta,
         delta in [0, DELTA_MAX] (clip load/resample/WAV write measured 0.004-0.158 s on this laptop, x2 for a cold
         cache, + <= 0.15 s Windows playback start)            -> p in (tau[w_f-1] - 0.3, tau[w_f] - 0.3 + DELTA_MAX]
  back : windows were collected at c = end + 1.2 + eta (eta in [0, ETA_MAX]) with tau[w_l] <= c < tau[w_l + 1], and
         end = p + D + lam (lam in [0, LAM_MAX] output latency); D = clip duration from its file
                                                                 -> p in (tau[w_l] - 1.2 - ETA_MAX - LAM_MAX - D, tau[w_l+1] - 1.2 - D]
A window logged at tau (last #FEAT part line, host clock) covers [tau - eps - 1.040, tau - eps] with eps in [0, EPS_MAX]
(device->host log latency). It is CONTAINED only if it lies inside [p, p + D] for every p in the bounded interval.
Labels: cry windows are kept only if contained (and within 3 nats of the clip's loudest kept window, the dataset
rule); non-cry windows are all kept (any extra portion is room noise, still non-cry; the next clip starts > 2 s later).
Writes ml/data/device/<session>/features_aligned.npz and ml/reports/capture_alignment_<session>.json.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import pathlib
import re
import sys

import numpy as np

ML = pathlib.Path(__file__).resolve().parents[1]
ROOT = ML.parent
sys.path.insert(0, str(ML))
import audio_io  # noqa: E402

DELTA_MAX, ETA_MAX, LAM_MAX, EPS_MAX, SPAN = 0.5, 0.1, 0.25, 0.08, 1.040
FEAT5 = re.compile(r"#FEAT,(\d+),5,")


def window_times(log_path: pathlib.Path) -> dict[int, float]:
    tau = {}
    for raw in log_path.read_text(encoding="utf-8", errors="replace").splitlines():
        if raw.startswith("#") or "\t" not in raw:
            continue
        ts, line = raw.split("\t", 1)
        m = FEAT5.search(line)
        if m:
            tau[int(m.group(1))] = dt.datetime.fromisoformat(ts).timestamp()
    return tau


def bound_start(tau, w_first, w_last, dur):
    """Feasible playback-start interval (lo, hi) or None if a needed timestamp is missing."""
    need = (w_first - 1, w_first, w_last, w_last + 1)
    if any(w not in tau for w in need):
        return None
    lo = max(tau[w_first - 1] - 0.3, tau[w_last] - 1.2 - ETA_MAX - LAM_MAX - dur)
    hi = min(tau[w_first] - 0.3 + DELTA_MAX, tau[w_last + 1] - 1.2 - dur)
    return lo, hi


def contained(t, p_lo, p_hi, dur):
    return (t - EPS_MAX - SPAN) >= p_hi and t <= p_lo + dur


def main(session: str, log: str, manifest: str) -> int:
    d = dict(np.load(ML / "data" / "device" / session / "features.npz"))
    tau = window_times(ROOT / log)
    man = {r["clip_id"]: r for r in csv.DictReader(open(ROOT / manifest, encoding="utf-8"))}
    keep = np.zeros(len(d["y"]), bool)
    is_cont = np.zeros(len(d["y"]), bool)
    clips = []
    for cid in dict.fromkeys(d["clip"].tolist()):
        m = d["clip"] == cid
        idx = np.where(m)[0]
        ws = d["window"][idx]
        info = {"clip_id": cid, "label": str(d["y"][idx][0]), "windows": int(len(idx))}
        if cid.startswith("silence:"):
            keep[idx] = True                         # nothing played: every window is room noise (non-cry)
            info.update(kind="silence", kept=int(len(idx)))
            clips.append(info)
            continue
        dur = len(audio_io.load(str(ML / "data" / "raw" / man[cid]["path"]), max_seconds=30)) / 16000
        b = bound_start(tau, int(ws.min()), int(ws.max()), dur)
        info.update(seconds=round(dur, 2))
        if b is None or b[0] > b[1]:
            info.update(status="inconsistent or missing timestamps", kept=0)
            if d["y"][idx][0] == 0:
                keep[idx] = True
                info["kept"] = int(len(idx))
            clips.append(info)
            continue
        p_lo, p_hi = b
        c = np.array([contained(tau[int(w)], p_lo, p_hi, dur) for w in ws])
        is_cont[idx] = c
        if d["y"][idx][0] == 1:
            sel = idx[c]
            if len(sel):
                lv = d["X"][sel, 64]
                sel = sel[lv >= lv.max() - 3.0]
            keep[sel] = True
        else:
            keep[idx] = True
        info.update(start_uncertainty_s=round(p_hi - p_lo, 3), contained=int(c.sum()), kept=int(keep[idx].sum()))
        clips.append(info)
    out = ML / "data" / "device" / session / "features_aligned.npz"
    np.savez_compressed(out, **d, contained=is_cont, keep=keep)
    cry = [c for c in clips if c["label"] == "1"]
    rep = {"session": session, "assumptions_s": {"delta_max": DELTA_MAX, "eta_max": ETA_MAX, "lam_max": LAM_MAX,
                                                "eps_max": EPS_MAX, "window_span": SPAN},
           "windows_total": int(len(keep)), "cry_windows_captured": int((d["y"] == 1).sum()),
           "cry_windows_kept": int((keep & (d["y"] == 1)).sum()), "noncry_windows_kept": int((keep & (d["y"] == 0)).sum()),
           "cry_clips_with_kept_windows": sum(1 for c in cry if c.get("kept", 0) > 0), "cry_clips": len(cry),
           "median_start_uncertainty_s": float(np.median([c["start_uncertainty_s"] for c in clips
                                                          if "start_uncertainty_s" in c])),
           "inconsistent_clips": [c["clip_id"] for c in clips if c.get("status")], "clips": clips}
    (ML / "reports" / f"capture_alignment_{session}.json").write_text(json.dumps(rep, indent=1) + "\n")
    print(json.dumps({k: v for k, v in rep.items() if k != "clips"}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:4]))
