"""Fix the train / validation / test split BEFORE any model is trained.

Rules
- Split unit = leakage group (same original recording, same app install, same speaker,
  same music creator). A group never appears in two splits.
- ESC-50: official folds keep source recordings together -> fold 5 = test, fold 4 =
  validation, folds 1-3 = train.
- Other sources: each group is assigned by a hash of (seed, group id): <0.15 test, <0.30
  validation, else train (~70/15/15 by group). A group's split never changes when other
  sources are added later.
- ml/manifest/split_overrides.json pins named groups (documented reason) - used once to keep
  unseen music for the independent test.
- The split file is hashed; ml/freeze.py and ml/evaluate_test.py refuse to run if it changes.

Usage: .venv\\Scripts\\python ml\\make_splits.py
"""
from __future__ import annotations

import csv
import hashlib
import json
import pathlib
import sys
from collections import Counter, defaultdict

ML = pathlib.Path(__file__).resolve().parent
SEED = 182


def main() -> int:
    rows = list(csv.DictReader(open(ML / "manifest" / "sources.csv", encoding="utf-8")))
    split_of_group: dict[str, str] = {}
    by_cat: dict[tuple[str, str], set[str]] = defaultdict(set)
    for r in rows:
        if r["source"] == "esc50":
            split_of_group[r["group"]] = {"5": "test", "4": "val"}.get(r["fold"], "train")
        else:
            by_cat[(r["source"], r["category"])].add(r["group"])
    for key in sorted(by_cat):
        for g in sorted(by_cat[key]):
            if g in split_of_group:
                continue
            u = int(hashlib.sha256(f"{SEED}:{g}".encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
            split_of_group[g] = "test" if u < 0.15 else "val" if u < 0.30 else "train"
    ov = ML / "manifest" / "split_overrides.json"
    if ov.exists():
        for g, s in json.loads(ov.read_text(encoding="utf-8"))["groups"].items():
            if g in split_of_group:
                split_of_group[g] = s
    # a group may span categories (rare): first assignment wins, applied to all its clips
    clips = [{"clip_id": r["clip_id"], "group": r["group"], "split": split_of_group[r["group"]],
              "label": r["label"], "source": r["source"], "category": r["category"]} for r in rows]
    # sanity: no group in two splits
    seen = defaultdict(set)
    for c in clips:
        seen[c["group"]].add(c["split"])
    assert all(len(s) == 1 for s in seen.values())
    out = {"seed": SEED, "rule": "group-disjoint; ESC-50 fold5=test fold4=val; others sha256(seed:group) <0.15 test <0.30 val", "clips": clips}
    text = json.dumps(out, indent=1, sort_keys=True)
    (ML / "manifest" / "splits.json").write_text(text + "\n", encoding="utf-8")
    digest = hashlib.sha256((text + "\n").encode()).hexdigest()
    cnt = Counter((c["split"], c["label"]) for c in clips)
    cat = Counter((c["split"], c["source"], c["label"]) for c in clips)
    summary = {"sha256": digest, "counts": {f"{k[0]}/{k[1]}": v for k, v in sorted(cnt.items())},
               "by_source": {"/".join(k): v for k, v in sorted(cat.items())}}
    (ML / "manifest" / "splits_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
