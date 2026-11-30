"""Preregistered playlist for the NEXT FINAL evaluation (preregistered 2026-11-20; formerly "HW-08 playlist") (built BEFORE the candidate is chosen; independent of any candidate result).

FRESH = test-split groups never played in HW-07 (playback_test.csv) and never used in C2 development (C2 uses
train/val only). They were part of the baseline's one offline digital test in 2026-11 (aggregate scores only).
REUSED = speech and music: every test-split speech/music group was already played in HW-07; these clips are the
HW-07 ones, flagged `reuse=HW-07` and reported separately - they are NOT unseen.
Selection: deterministic (seed 182), cry = all fresh cry clips (one pass per group, then the rest); household = 30
fresh ESC-50 clips round-robin over categories. Output: ml/manifest/playback_final_next.csv (+ reuse column).
"""
from __future__ import annotations

import csv
import hashlib
import json
import pathlib
import random
import sys
from collections import defaultdict

ML = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ML))
from make_playback_manifest import family  # noqa: E402

N_HOUSEHOLD = 30


def main() -> int:
    splits = {c["clip_id"]: c for c in json.loads((ML / "manifest" / "splits.json").read_text())["clips"]}
    src = {r["clip_id"]: r for r in csv.DictReader(open(ML / "manifest" / "sources.csv", encoding="utf-8"))}
    hw07 = list(csv.DictReader(open(ML / "manifest" / "playback_test.csv", encoding="utf-8")))
    used = {r["group"] for r in hw07}
    rnd = random.Random(182)
    fresh = sorted(cid for cid, s in splits.items() if s["split"] == "test" and s["group"] not in used)
    cry = [c for c in fresh if splits[c]["label"] == "cry"]
    rnd.shuffle(cry)
    by_cat = defaultdict(list)
    for c in fresh:
        if splits[c]["label"] != "cry" and family(splits[c]["category"]) == "household_env":
            by_cat[splits[c]["category"]].append(c)
    cats = sorted(by_cat)
    rnd.shuffle(cats)
    for k in cats:
        rnd.shuffle(by_cat[k])
    house = []
    while len(house) < N_HOUSEHOLD and any(by_cat.values()):
        for k in cats:
            if by_cat[k] and len(house) < N_HOUSEHOLD:
                house.append(by_cat[k].pop())
    rows = []
    for cid in cry + house:
        s, r = splits[cid], src[cid]
        p = ML / "data" / "raw" / r["path"]
        rows.append({"clip_id": cid, "path": r["path"], "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
                     "label": s["label"], "category": s["category"], "family": family(s["category"]), "split": "test",
                     "group": s["group"], "licence": r["licence"], "attribution": r["attribution"], "reuse": ""})
    for r in hw07:
        if r["family"] in ("speech", "music"):
            rows.append({**r, "reuse": "HW-07"})
    out = ML / "manifest" / "playback_final_next.csv"
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    fams = defaultdict(int)
    for r in rows:
        fams[(r["family"], r["reuse"] or "fresh")] += 1
    print(out, len(rows), dict(fams), "cry groups", len({r["group"] for r in rows if r["label"] == "cry"}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
