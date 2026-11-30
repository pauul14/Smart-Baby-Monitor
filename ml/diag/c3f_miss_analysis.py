"""PRE-CAPTURE DIAGNOSTIC (planning only; selects nothing): which t30 cry trials does the C3E recipe miss out of fold,
and why? Training data only: t30 (HW-08 train capture) + C3E out-of-fold predictions (ml/data/c3e/oof_w40_a1_no64.npz)
+ ambient TRAIN. v30f (spent), ambient development/holdout, test split, final playlist and HW-07 are never read.

Per cry trial: windows, contained cry windows, windows with p >= 0.9, fired (3-of-5 @ 0.9), level above room tone
(mean feature [64] of the contained windows minus the median of the t30 silence windows; nats; 1 nat = 8.7 dB in
power terms of this log-energy feature), source category, clip seconds.
Also the out-of-fold rule trade-off (cry recall vs ambient episodes) for a few looser rules.
Writes ml/reports/c3f_miss_analysis.json.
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
import c3e  # noqa: E402


def main() -> int:
    dv = c3d.device(c3d.T30)
    am = c3e.ambient("train")
    z = np.load(ML / "data" / "c3e" / "oof_w40_a1_no64.npz")
    pd, pa = z["dev"], z["amb"]
    sil = np.concatenate([np.arange(t["start"], t["end"]) for t in dv["trials"] if t["clip"].startswith("silence:")])
    room = float(np.median(dv["X"][sil, 64]))
    rows = []
    for t in dv["trials"]:
        if not t["cry"]:
            continue
        s, e = t["start"], t["end"]
        cw = np.arange(s, e)[dv["y"][s:e] == 1]
        p = pd[s:e]
        rows.append({"clip": t["clip"], "category": t["clip"].split(":")[0] + ":" + ("esc50" if t["clip"].startswith("esc50") else t["clip"].rsplit("-", 1)[-1]),
                     "seconds": round(t["seconds"], 1), "windows": int(e - s), "cry_windows": int(len(cw)),
                     "hits_ge_0.9": int((p >= 0.9).sum()), "max_p": round(float(p.max()), 3),
                     "fired_3of5_0.9": bool(c3d.S.fires(p, 0.9, 3, 5)),
                     "level_above_room_nats": round(float(dv["X"][cw, 64].mean() - room), 3) if len(cw) else None})
    hit = [r for r in rows if r["fired_3of5_0.9"]]
    miss = [r for r in rows if not r["fired_3of5_0.9"]]

    def med(rs, k):
        v = [r[k] for r in rs if r[k] is not None]
        return round(float(np.median(v)), 3) if v else None

    lv = np.array([r["level_above_room_nats"] for r in rows], float)
    fired = np.array([r["fired_3of5_0.9"] for r in rows])
    q = np.quantile(lv, [1 / 3, 2 / 3])
    terc = []
    for lo, hi, nm in ((-np.inf, q[0], "lowest third"), (q[0], q[1], "middle third"), (q[1], np.inf, "highest third")):
        m = (lv > lo) & (lv <= hi)
        terc.append({"tercile": nm, "level_range_nats": [round(float(lv[m].min()), 3), round(float(lv[m].max()), 3)],
                     "trials": int(m.sum()), "recall_3of5_0.9": round(float(fired[m].mean()), 3)})
    tradeoff = {}
    for k, n, thr in ((3, 5, 0.9), (2, 4, 0.9), (2, 3, 0.9), (3, 5, 0.8), (2, 4, 0.8), (2, 3, 0.8), (3, 5, 0.7)):
        d = c3d.dev_metrics(pd, dv["trials"], thr, k, n)
        a = c3e.amb_metrics(pa, am["group"], thr, k, n)
        tradeoff[f"{k}/{n}@{thr}"] = {"t30_cry_recall": round(d["recall"], 3), "t30_noncry_fp_of_70": d["fp"],
                                      "ambient_train_episodes_60min": a["episodes"]}
    rep = {"note": "PRE-CAPTURE planning diagnostic; C3E out-of-fold on t30 (training data); selects nothing",
           "room_tone_level_median_nats": round(room, 3),
           "summary": {"cry_trials": len(rows), "missed": len(miss),
                       "median_level_above_room_hit": med(hit, "level_above_room_nats"),
                       "median_level_above_room_miss": med(miss, "level_above_room_nats"),
                       "median_hits_ge_0.9_miss": med(miss, "hits_ge_0.9"), "median_max_p_miss": med(miss, "max_p"),
                       "missed_with_max_p_ge_0.9": sum(r["max_p"] >= 0.9 for r in miss),
                       "median_seconds_hit": med(hit, "seconds"), "median_seconds_miss": med(miss, "seconds")},
           "recall_by_level_tercile": terc, "oof_rule_tradeoff": tradeoff, "missed_trials": miss}
    (ML / "reports" / "c3f_miss_analysis.json").write_text(json.dumps(rep, indent=1) + "\n")
    print(json.dumps({k: rep[k] for k in ("room_tone_level_median_nats", "summary", "recall_by_level_tercile", "oof_rule_tradeoff")}, indent=1))
    for r in miss:
        print(r)
    return 0


if __name__ == "__main__":
    sys.exit(main())
