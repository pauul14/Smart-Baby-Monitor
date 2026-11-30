"""Build a playback manifest (clip list with SHA-256, licence, label, split, group) for an
approved hardware session.

  --split train : device-domain TRAINING capture (balanced by category; allowed any time)
  --split test  : the independent evaluation set (E1) - REFUSED unless `ml/freeze.py --verify`
                  passes, so the held-out test set is never listed before the pipeline is frozen.

Usage: .venv\\Scripts\\python ml\\make_playback_manifest.py --split train --cry 40 --noncry 60 --out ml/manifest/playback_train.csv
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import pathlib
import random
import subprocess
import sys
from collections import defaultdict

ML = pathlib.Path(__file__).resolve().parent
RAW = ML / "data" / "raw"
FAMILY = {"speech": "speech", "silence": "silence"}


def family(cat: str) -> str:
    if cat.startswith("music"):
        return "music"
    if cat.startswith("infant_cry") or cat == "crying_baby":
        return "cry"
    return FAMILY.get(cat, "household_env")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["train", "val", "test"], required=True)
    ap.add_argument("--cry", type=int, default=40)
    ap.add_argument("--noncry", type=int, default=60)
    ap.add_argument("--seed", type=int, default=182)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    if a.split == "test":
        r = subprocess.run([sys.executable, str(ML / "freeze.py"), "--verify"])
        if r.returncode != 0:
            print("refusing: the test playback list may only be built after the pipeline is frozen")
            return 2
    splits = {c["clip_id"]: c for c in json.loads((ML / "manifest" / "splits.json").read_text())["clips"]}
    src = {r["clip_id"]: r for r in csv.DictReader(open(ML / "manifest" / "sources.csv", encoding="utf-8"))}
    rnd = random.Random(a.seed)
    pools = defaultdict(list)
    for cid, s in splits.items():
        if s["split"] != a.split or cid not in src:
            continue
        pools[family(s["category"])].append(cid)
    for k in pools:
        pools[k].sort()
        rnd.shuffle(pools[k])
    # cry: one clip per group first (spreads sources/babies); non-cry: round-robin across families
    def pick(fams, n):
        out, used_groups = [], set()
        while len(out) < n and any(pools[f] for f in fams):
            for f in fams:
                for i, cid in enumerate(pools[f]):
                    g = splits[cid]["group"]
                    if g not in used_groups or all(splits[c]["group"] in used_groups for c in pools[f]):
                        out.append(cid)
                        used_groups.add(g)
                        pools[f].pop(i)
                        break
                if len(out) >= n:
                    break
        return out
    chosen = pick(["cry"], a.cry) + pick(["speech", "music", "household_env"], a.noncry)
    rows = []
    for cid in chosen:
        s, r = splits[cid], src[cid]
        p = RAW / r["path"]
        rows.append({"clip_id": cid, "path": r["path"], "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
                     "label": s["label"], "category": s["category"], "family": family(s["category"]),
                     "split": s["split"], "group": s["group"], "licence": r["licence"], "attribution": r["attribution"]})
    out = pathlib.Path(a.out)
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    fams = defaultdict(int)
    for r in rows:
        fams[r["family"]] += 1
    print(f"{out}: {len(rows)} clips {dict(fams)} (silence episodes are added live by the runner)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
