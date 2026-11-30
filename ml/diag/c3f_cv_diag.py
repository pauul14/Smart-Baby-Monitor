"""POST-SELECTION DIAGNOSTIC (training data only; descriptive; changes nothing): why C3F found no CV point with
recall >= 0.70 under its caps. Reads C3F out-of-fold predictions (ml/data/c3f/oof.npz) and, for comparison on the
same t30 trials, C3E's (ml/data/c3e/oof_w40_a1_no64.npz). HW-09 validation blocks, the ambient development block,
the reserved holdout, v30f, the test split and the final playlist are NOT read. Writes ml/reports/c3f_cv_diag.json.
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
import c3f  # noqa: E402

S = c3d.S


def main() -> int:
    _, _, rid, rend = c3d.sim("train")
    bench = np.isin(np.array([rend[r]["kind"] for r in rid]), ["B0", "B1", "B2", "B3"])
    dv = c3f.train_device()
    am = c3e.ambient("train")
    z = np.load(ML / "data" / "c3f" / "oof.npz")
    ze = np.load(ML / "data" / "c3e" / "oof_w40_a1_no64.npz")
    ps, r_ = z["sim"][bench], rid[bench]
    t30 = [t for t in dv["trials"] if t["session"] == dv["sessions"][0]]
    rows = []
    for (k, n) in S.RULES:
        for thr in S.THRESHOLDS:
            D = c3d.dev_metrics(z["dev"], dv["trials"], thr, k, n)
            A = c3e.amb_metrics(z["amb"], am["group"], thr, k, n)
            P = S.rule_metrics(ps, r_, rend, S.PLAYBACK, thr, k, n)
            C = S.rule_metrics(ps, r_, rend, ("B0",), thr, k, n)
            fails = [nm for nm, bad in (("ambient>2/h", A["per_hour"] > c3f.CAPS["amb_per_hour"] + 1e-9),
                                        ("device_nc_fa>2", D["fp"] > c3f.CAPS["dev_fa_max"]),
                                        ("sim_playback_fa>2.5%", P["fa_rate"] > c3f.CAPS["playback_fa"]),
                                        ("clean_fa>1.5%", C["fa_rate"] > c3f.CAPS["clean_fa"])) if bad]
            rows.append({"rule": f"{k}/{n}@{thr}", "cv_recall": round(D["recall"], 3), "tp": D["tp"], "n_cry": D["tp"] + D["fn"],
                         "device_nc_fp": D["fp"], "ambient_episodes_60min": A["episodes"],
                         "sim_playback_fa": round(P["fa_rate"], 4), "clean_fa": round(C["fa_rate"], 4), "fails": fails})
    top = sorted(rows, key=lambda r: -r["cv_recall"])
    binding = {}
    for r in rows:
        if r["cv_recall"] >= 0.70:
            for f in r["fails"]:
                binding[f] = binding.get(f, 0) + 1
    same = {}
    for k, n, thr in ((3, 5, 0.9), (3, 5, 0.95), (3, 5, 0.99)):
        same[f"{k}/{n}@{thr}"] = {"t30_c3f_oof": c3d.dev_metrics(z["dev"], dv["trials"], thr, k, n,
                                                                select=lambda t: t["session"] == dv["sessions"][0])["tp"],
                                  "t30_c3e_oof": c3d.dev_metrics(ze["dev"], t30_shift(t30), thr, k, n)["tp"],
                                  "c3f_ambient_episodes": c3e.amb_metrics(z["amb"], am["group"], thr, k, n)["episodes"],
                                  "c3e_ambient_episodes": c3e.amb_metrics(ze["amb"], am["group"], thr, k, n)["episodes"]}
    rep = {"note": "post-selection diagnostic on training data only; C3F failed criterion (a); nothing here may "
                   "re-select or re-tune C3F", "points_with_cv_recall_ge_0.70": sum(r["cv_recall"] >= 0.70 for r in rows),
           "cap_failures_among_points_with_recall_ge_0.70": binding, "top_recall_points": top[:12],
           "t30_same_rule_c3f_vs_c3e_tp_of_40": same}
    (ML / "reports" / "c3f_cv_diag.json").write_text(json.dumps(rep, indent=1) + "\n")
    print(json.dumps({k: rep[k] for k in ("points_with_cv_recall_ge_0.70", "cap_failures_among_points_with_recall_ge_0.70",
                                          "t30_same_rule_c3f_vs_c3e_tp_of_40")}, indent=1))
    for r in top[:12]:
        print(r)
    return 0


def t30_shift(trials):
    """t30 trials come first in train_device(), so their indices equal those of c3d.device(T30) used by C3E."""
    return trials


if __name__ == "__main__":
    sys.exit(main())
