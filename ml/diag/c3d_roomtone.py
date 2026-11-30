"""POST-HOC diagnostic (after the single C3D validation; changes nothing): room-tone (silence) behaviour of C3D on the
HW-08 device captures. Compares t30 silences (out-of-fold, w=0 and the selected w) with v30f silences (final model).
Writes ml/reports/c3d_posthoc_roomtone.json. Descriptive only - nothing here may be used to tune C3D or to re-score v30f.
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


def main() -> int:
    sel = json.loads((ML / "reports" / "c3d_selection.json").read_text())["R"]
    w, thr, k, n = sel["w"], sel["thr"], sel["k"], sel["n"]
    P = json.loads((ML / "c2" / "model_c3d.json").read_text())
    dt, dv = c3d.device(c3d.T30), c3d.device(c3d.V30)
    oof = {ww: np.load(ML / "data" / "c3d" / f"oof_w{ww}.npz")["dev"] for ww in (0, w)}
    pv = np.clip(prob(P, dv["X"]), 0, 1)

    def sil(d):
        return [t for t in d["trials"] if t["clip"].startswith("silence:")]

    def row(d, t, p):
        s, e = t["start"], t["end"]
        return {"level_nats": round(float(d["X"][s:e, 64].mean()), 3), "harmonicity": round(float(d["X"][s:e, 68].mean()), 3),
                "max_p": round(float(p[s:e].max()), 3), "mean_p": round(float(p[s:e].mean()), 3),
                "fires": bool(c3d.S.fires(p[s:e], thr, k, n))}

    t30 = [dict(row(dt, t, oof[w]), max_p_w0=round(float(oof[0][t["start"]:t["end"]].max()), 3)) for t in sil(dt)]
    v30 = [row(dv, t, pv) for t in sil(dv)]
    idx = np.concatenate([np.arange(t["start"], t["end"]) for t in sil(dv)])
    hits = (pv[idx] >= thr).astype(int)
    on = np.convolve(hits, np.ones(n, int))[: len(hits)] >= k
    episodes = int(on[0]) + int((~on[:-1] & on[1:]).sum())
    rep = {"note": "POST-HOC, after the single C3D validation; descriptive only; not part of the predeclared test",
           "point": {"w": w, "threshold": thr, "k": k, "n": n},
           "t30_silences_oof": t30, "v30f_silences_final_model": v30,
           "summary": {"t30_level_mean": round(float(np.mean([r["level_nats"] for r in t30])), 3),
                       "v30f_level_mean": round(float(np.mean([r["level_nats"] for r in v30])), 3),
                       "t30_silences_max_p_ge_thr": sum(r["max_p"] >= thr for r in t30),
                       "v30f_silences_max_p_ge_thr": sum(r["max_p"] >= thr for r in v30),
                       "v30f_roomtone_windows": int(len(idx)), "v30f_roomtone_windows_p_ge_thr": int(hits.sum()),
                       "v30f_roomtone_seconds": round(len(idx) * 1.024, 1), "alarm_episodes_concatenated": episodes,
                       "poisson95_episodes_per_hour": [round(0.0253 * 3600 / (len(idx) * 1.024), 1),
                                                       round(5.572 * 3600 / (len(idx) * 1.024), 1)] if episodes == 1 else None}}
    (ML / "reports" / "c3d_posthoc_roomtone.json").write_text(json.dumps(rep, indent=1) + "\n")
    print(json.dumps(rep["summary"], indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
