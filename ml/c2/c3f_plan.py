"""HW-09 capture plan for candidate C3F (deterministic; no audio is played here).

Picks PREVIOUSLY UNCAPTURED cry groups from the existing partitions, keeping them separate:
  train partition -> C3F training captures, val partition -> C3F validation captures (never mixed).
Excluded: every group in any earlier playlist or device capture (t30, v30f, playback_val*.csv, final/test playlists),
and the test split. Test split, final playlist and HW-07 outcomes are never read for scores.

Rules (declared in ml/c2/BENCHMARK.md 'Candidate C3F'):
  train: all free ESC-50 crying_baby groups (the weakest source out of fold, ml/reports/c3f_miss_analysis.json),
         one free group per non-hungry Donate-a-cry category, then hungry groups by hash rank, up to N_TRAIN.
  val:   free val groups (all Donate-a-cry 'hungry'; no free val ESC-50 group exists) by hash rank, up to N_VAL.
  one clip per group (lowest hash); distance alternates along that ordered list (29.7, 36.4, 29.7, ...).
  ambient trials: AMB_PER_VAL_BLOCK no-playback AMBIENT NON-CRY trials (6 s, operator-described room conditions) at the end of each validation block (none in training blocks).
Total trials = N_TRAIN + N_VAL + 2 * AMB_PER_VAL_BLOCK <= 40.

  python ml/c2/c3f_plan.py      writes ml/manifest/playback_hw09_{t30,v30,t36,v36}.csv + ml/reports/hw09_capture_plan.json
"""
from __future__ import annotations

import csv
import glob
import hashlib
import json
import pathlib
import sys

import soundfile as sf

ML = pathlib.Path(__file__).resolve().parents[1]
RAW = ML / "data" / "raw"
MAN = ML / "manifest"
N_TRAIN, N_VAL, AMB_PER_VAL_BLOCK, CAP = 16, 20, 2, 40
OVERHEAD_S = 1.92        # per clip, measured on both HW-08 captures (t30 and v30f): settle 1.2 s + load/checks
AMBIENT_S = 6.0
FIELDS = ["clip_id", "path", "sha256", "label", "category", "family", "split", "group", "licence", "attribution"]


def h(tag, s):
    return hashlib.sha256(f"c3f:{tag}:{s}".encode()).hexdigest()


def sha_file(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def seconds(path):
    i = sf.info(str(RAW / path))
    return min(i.frames / i.samplerate, 30.0)          # capture_training plays at most 30 s


def used_groups():
    """Groups captured on the board (device feature files) + every group of the test / final playlists.
    playback_train.csv / playback_val.csv are the HW-08 DECLARED lists: their captured groups come from the device
    files; their 25 never-played val groups stay eligible ("previously uncaptured")."""
    used = set()
    for f in glob.glob(str(MAN / "playback_*.csv")):
        name = pathlib.Path(f).name
        if name.startswith("playback_hw09_") or name in ("playback_train.csv", "playback_val.csv"):
            continue
        used |= {r["group"] for r in csv.DictReader(open(f, encoding="utf-8"))}
    import numpy as np
    for f in glob.glob(str(ML / "data" / "device" / "*" / "features*.npz")):
        used |= set(np.load(f)["group"].tolist())
    return used


def plan():
    clips = json.loads((MAN / "splits.json").read_text())["clips"]
    src = {r["clip_id"]: r for r in csv.DictReader(open(MAN / "sources.csv", encoding="utf-8"))}
    used = used_groups()
    by_group = {}
    for c in clips:
        if c["label"] == "cry" and c["split"] in ("train", "val") and c["group"] not in used:
            by_group.setdefault((c["split"], c["group"]), []).append(c)
    pick = {k: min(v, key=lambda c: h("clip", c["clip_id"])) for k, v in by_group.items()}

    train = sorted([c for (sp, _), c in pick.items() if sp == "train"], key=lambda c: h("train", c["group"]))
    esc = [c for c in train if c["source"] == "esc50"]
    other_cats = sorted({c["category"] for c in train if c["source"] == "donateacry"} - {"infant_cry_hungry"})
    firsts = [next(c for c in train if c["category"] == cat) for cat in other_cats]
    hungry = [c for c in train if c["category"] == "infant_cry_hungry"]
    tsel = (esc + firsts + hungry)[:N_TRAIN]
    vsel = sorted([c for (sp, _), c in pick.items() if sp == "val"], key=lambda c: h("val", c["group"]))[:N_VAL]

    def split_distance(sel):                       # alternate along the stratified order -> equal halves, ESC-50 4/3
        return sel[0::2], sel[1::2]

    t30, t36 = split_distance(tsel)
    v30, v36 = split_distance(vsel)
    blocks = {"t30": t30, "v30": v30, "t36": t36, "v36": v36}
    rows = {}
    for b, sel in blocks.items():
        rows[b] = []
        for c in sel:
            s = src[c["clip_id"]]
            rows[b].append({"clip_id": c["clip_id"], "path": s["path"], "sha256": sha_file(RAW / s["path"]),
                            "label": "cry", "category": c["category"], "family": "cry", "split": c["split"],
                            "group": c["group"], "licence": s["licence"], "attribution": s["attribution"]})
    return rows, used, by_group


def main() -> int:
    rows, used, by_group = plan()
    groups = {b: {r["group"] for r in rs} for b, rs in rows.items()}
    allg = [g for rs in rows.values() for g in (r["group"] for r in rs)]
    assert len(allg) == len(set(allg)), "a group appears twice"
    assert not (set(allg) & used), "a previously played/captured group was selected"
    assert all(r["split"] == "train" for b in ("t30", "t36") for r in rows[b])
    assert all(r["split"] == "val" for b in ("v30", "v36") for r in rows[b])
    n_trials = sum(len(r) for r in rows.values()) + 2 * AMB_PER_VAL_BLOCK
    assert n_trials <= CAP, n_trials
    est = {}
    for b, rs in rows.items():
        audio = sum(seconds(r["path"]) for r in rs)
        sil = AMB_PER_VAL_BLOCK if b.startswith("v") else 0
        est[b] = {"clips": len(rs), "ambient_trials": sil, "audio_s": round(audio, 1),
                  "playback_block_s": round(audio + OVERHEAD_S * len(rs) + AMBIENT_S * sil, 1),
                  "sources": {s: sum(r["group"].startswith(s + ":") for r in rs) for s in ("dac", "esc50")}}
        with open(MAN / f"playback_hw09_{b}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=FIELDS)
            w.writeheader()
            w.writerows(rs)
    free = {sp: sum(1 for (s, _) in by_group if s == sp) for sp in ("train", "val")}
    rep = {"rule": __doc__.split("Rules")[1].split("python ml/c2")[0].strip(),
           "free_cry_groups_before_selection": free, "trials_total": n_trials, "cap": CAP,
           "blocks": est, "playback_total_s": round(sum(e["playback_block_s"] for e in est.values()), 1),
           "overhead_per_clip_s": OVERHEAD_S, "ambient_trial_s": AMBIENT_S,
           "manifest_sha256": {b: sha_file(MAN / f"playback_hw09_{b}.csv") for b in rows},
           "groups": {b: sorted(g) for b, g in groups.items()}}
    (ML / "reports" / "hw09_capture_plan.json").write_text(json.dumps(rep, indent=1) + "\n")
    print(json.dumps({k: rep[k] for k in ("free_cry_groups_before_selection", "trials_total", "blocks", "playback_total_s")}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
