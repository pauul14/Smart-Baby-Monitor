"""Turn the split clips into labelled 1.024 s window features with the firmware extractor.

- Window labels: windows of non-cry clips -> 0 (all windows, incl. quiet ones).
  Windows of cry clips -> 1 only if loud relative to the clip (mean log-energy within
  3 nats ~ 13 dB of the clip's loudest window); quieter cry-clip windows are excluded
  as ambiguous (gaps between cries), not used as negatives.
- Variants: 'clean' for every split; training clips get N_AUG device-like augmentations
  (ml/audio_io.augment); validation/test clips get ONE fixed-seed augmentation 'dev'
  used only to estimate robustness. The noise bank uses training ESC-50 clips only.
- Synthetic room-tone 'silence' clips are added to every split (separate seeds).
- Long clips are capped: at most MAX_WIN windows, evenly spread.
Output: ml/data/cache/features_{train,val,test}.npz (git-ignored) + feature_stats.json.
"""
from __future__ import annotations

import json
import pathlib
import sys
import time
from collections import Counter

import numpy as np

ML = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ML))
import audio_io  # noqa: E402
import featlib  # noqa: E402

RAW = ML / "data" / "raw"
CACHE = ML / "data" / "cache"
N_AUG = {"cry": 3, "noncry": 1}
MAX_WIN = 12
MAX_SECONDS = 90
SILENCE_CLIPS = {"train": 80, "val": 20, "test": 20}
NOISE_CATS = {"rain", "wind", "washing_machine", "vacuum_cleaner", "clock_tick", "keyboard_typing", "footsteps",
              "crackling_fire", "water_drops", "pouring_water", "door_wood_creaks", "mouse_click", "engine",
              "airplane", "train", "car_horn", "insects", "crickets"}


def pick_windows(n: int) -> np.ndarray:
    if n <= MAX_WIN:
        return np.arange(n)
    return np.unique(np.linspace(0, n - 1, MAX_WIN).round().astype(int))


def main() -> int:
    splits = json.loads((ML / "manifest" / "splits.json").read_text(encoding="utf-8"))["clips"]
    import csv
    paths = {r["clip_id"]: r["path"] for r in csv.DictReader(open(ML / "manifest" / "sources.csv", encoding="utf-8"))}
    CACHE.mkdir(parents=True, exist_ok=True)
    rng_bank = np.random.default_rng(7)
    noise_bank = []
    for c in splits:
        if c["split"] == "train" and c["source"] == "esc50" and c["category"] in NOISE_CATS and rng_bank.random() < 0.5:
            noise_bank.append(audio_io.load(str(RAW / paths[c["clip_id"]])))
    print("noise bank clips:", len(noise_bank))
    stats = {}
    t0 = time.time()
    with featlib.Extractor() as ext:
        for split in ("train", "val", "test"):
            X, y, meta = [], [], []
            rng = np.random.default_rng({"train": 1, "val": 2, "test": 3}[split])
            items = [c for c in splits if c["split"] == split]
            items += [{"clip_id": f"silence:{split}:{i}", "label": "noncry", "category": "silence", "source": "synthetic",
                       "group": f"silence:{split}:{i}"} for i in range(SILENCE_CLIPS[split])]
            for k, c in enumerate(items):
                try:
                    if c["source"] == "synthetic":
                        x = audio_io.silence_clip(rng)
                    else:
                        x = audio_io.load(str(RAW / paths[c["clip_id"]]), max_seconds=MAX_SECONDS)
                except Exception as e:  # noqa: BLE001 - unreadable file: record and skip
                    print("skip", c["clip_id"], e)
                    continue
                variants = [("clean", x)]
                if split == "train":
                    variants += [(f"aug{j}", audio_io.augment(x, rng, noise_bank)) for j in range(N_AUG[c["label"]])]
                else:
                    variants += [("dev", audio_io.augment(x, rng, noise_bank))]
                for vname, xv in variants:
                    F = ext(audio_io.to_pcm(xv))
                    if len(F) == 0:
                        continue
                    idx = pick_windows(len(F))
                    F = F[idx]
                    if c["label"] == "cry":
                        keep = F[:, 64] >= F[:, 64].max() - 3.0
                        F, idx = F[keep], idx[keep]
                    X.append(F)
                    y.append(np.full(len(F), 1 if c["label"] == "cry" else 0, np.int8))
                    meta += [(c["clip_id"], c["group"], c["category"], c["source"], vname, int(w)) for w in idx]
                if k % 200 == 0:
                    print(f"{split}: {k}/{len(items)}  {time.time() - t0:.0f}s")
            X = np.concatenate(X).astype(np.float32)
            y = np.concatenate(y)
            m = np.array(meta, dtype=object)
            np.savez_compressed(CACHE / f"features_{split}.npz", X=X, y=y, clip=m[:, 0].astype(str), group=m[:, 1].astype(str),
                                category=m[:, 2].astype(str), source=m[:, 3].astype(str), variant=m[:, 4].astype(str),
                                window=m[:, 5].astype(int))
            stats[split] = {"windows": int(len(y)), "cry_windows": int(y.sum()), "noncry_windows": int((y == 0).sum()),
                            "clips": len({mm[0] for mm in meta}),
                            "by_variant": dict(Counter(mm[4] for mm in meta))}
            print(split, stats[split])
    (ML / "manifest" / "feature_stats.json").write_text(json.dumps(stats, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
