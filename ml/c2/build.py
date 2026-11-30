"""Build C2 feature sets with the FIRMWARE extractor (featlib -> src/audio/features.c). Resumable (chunk files).

train : per clip  clean + B1/B2/B3-like renditions (for cross-validated selection) + broad training renditions
        (cry 6, non-cry 2, silence 2); environmental noise only from TRAIN-split ESC-50 clips.
val   : benchmark renditions B0 (clean, no padding) and B1, B2, B3 (fixed seeds); env noise from VAL-split clips.
Output: ml/data/c2/{split}_NNN.npz chunks, then ml/data/c2/{split}.npz (windows) + {split}_rend.json (renditions).
The test split is never read.
"""
from __future__ import annotations

import csv
import hashlib
import json
import pathlib
import sys
import time

import numpy as np

ML = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ML))
sys.path.insert(0, str(ML / "c2"))
import os  # noqa: E402

import audio_io  # noqa: E402
import sim  # noqa: E402

CAND = os.environ.get("CAND", "c2")
if CAND == "c3":
    import featlib_c3 as featlib  # noqa: E402
else:
    import featlib  # noqa: E402

RAW = ML / "data" / "raw"
OUT = ML / "data" / CAND
MAX_SECONDS = 15
CHUNK = 250
SILENCE = {"train": 80, "val": 20}
N_BROAD = {"cry": 6, "noncry": 2, "silence": 2}
NOISE_CATS = {"rain", "wind", "washing_machine", "vacuum_cleaner", "clock_tick", "keyboard_typing", "footsteps",
              "crackling_fire", "water_drops", "pouring_water", "door_wood_creaks", "mouse_click", "engine",
              "airplane", "train", "car_horn", "insects", "crickets"}


def fold_of(group: str) -> int:
    return int(hashlib.sha256(group.encode()).hexdigest(), 16) % 5


def items_for(split: str):
    splits = json.loads((ML / "manifest" / "splits.json").read_text(encoding="utf-8"))["clips"]
    paths = {r["clip_id"]: r["path"] for r in csv.DictReader(open(ML / "manifest" / "sources.csv", encoding="utf-8"))}
    items = [dict(c, path=paths[c["clip_id"]]) for c in splits if c["split"] == split]
    items += [{"clip_id": f"silence:{split}:{i}", "label": "noncry", "category": "silence", "source": "synthetic",
               "group": f"silence:{split}:{i}", "path": None} for i in range(SILENCE[split])]
    bank = [dict(c, path=paths[c["clip_id"]]) for c in splits
            if c["split"] == split and c["source"] == "esc50" and c["category"] in NOISE_CATS]
    return items, bank


def renditions(split, c, x, rng, env_bank):
    """Yield (kind, mix, sig, noise). Clean has sig = x, noise = 0 and no padding."""
    yield "B0", x, x, None
    for b, cond in sim.BENCH.items():
        kw = dict(level_db=cond["level_db"], floor_db=cond["floor_db"])
        if "env_snr" in cond:
            kw.update(env_bank=env_bank, env_snr=cond["env_snr"])
        yield (b,) + sim.render(x, rng, **kw)
    if split == "train":
        kind = "silence" if c["source"] == "synthetic" else c["label"]
        for j in range(N_BROAD[kind]):
            env = rng.random() < sim.TRAIN_ENV_P
            yield (f"aug{j}",) + sim.render(x, rng, level_db=sim.TRAIN_BROAD["level_db"],
                                            floor_db=sim.TRAIN_BROAD["floor_db"], env_bank=env_bank if env else None,
                                            env_snr=sim.TRAIN_ENV_SNR if env else None)


def main(split: str) -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    items, bank_items = items_for(split)
    env_bank = [audio_io.load(str(RAW / b["path"]), max_seconds=MAX_SECONDS) for b in bank_items]
    print(split, "clips", len(items), "env bank", len(env_bank))
    t0 = time.time()
    with featlib.Extractor() as ext:
        for ci in range(0, len(items), CHUNK):
            fn = OUT / f"{split}_{ci // CHUNK:03d}.npz"
            if fn.exists():
                continue
            X, Y, R, rend = [], [], [], []
            for c in items[ci:ci + CHUNK]:
                seed = int(hashlib.sha256(f"{split}:{c['clip_id']}".encode()).hexdigest()[:8], 16)
                rng = np.random.default_rng(seed)
                try:
                    x = audio_io.silence_clip(rng) if c["path"] is None else \
                        audio_io.load(str(RAW / c["path"]), max_seconds=MAX_SECONDS)
                except Exception as e:  # noqa: BLE001
                    print("skip", c["clip_id"], e)
                    continue
                for kind, mix, sig_c, noise_c in renditions(split, c, x, rng, env_bank):
                    F = ext(audio_io.to_pcm(mix))
                    if len(F) == 0:
                        continue
                    if c["label"] != "cry":
                        y = np.zeros(len(F), np.int8)
                    elif noise_c is None:
                        y = np.where(F[:, 64] >= F[:, 64].max() - 3.0, 1, -1).astype(np.int8)
                    else:
                        y = sim.cry_labels(sig_c, noise_c, len(F))
                    rid = len(rend)
                    rend.append({"clip_id": c["clip_id"], "group": c["group"], "label": c["label"],
                                 "category": c["category"], "source": c["source"], "fold": fold_of(c["group"]),
                                 "kind": kind, "seconds": round(len(mix) / sim.FS, 2), "nwin": int(len(F))})
                    X.append(F.astype(np.float32))
                    Y.append(y)
                    R.append(np.full(len(F), rid, np.int32))
            np.savez_compressed(fn, X=np.concatenate(X), y=np.concatenate(Y), rid=np.concatenate(R),
                                rend=np.array(json.dumps(rend)))
            print(f"{split} chunk {ci // CHUNK}: {len(rend)} renditions, {sum(len(a) for a in Y)} windows, "
                  f"{time.time() - t0:.0f}s")
    # merge
    X, Y, R, rend = [], [], [], []
    for fn in sorted(OUT.glob(f"{split}_[0-9][0-9][0-9].npz")):
        d = np.load(fn)
        r = json.loads(str(d["rend"]))
        X.append(d["X"])
        Y.append(d["y"])
        R.append(d["rid"] + len(rend))
        rend += r
    np.savez_compressed(OUT / f"{split}.npz", X=np.concatenate(X), y=np.concatenate(Y), rid=np.concatenate(R))
    (OUT / f"{split}_rend.json").write_text(json.dumps(rend) + "\n")
    print(split, "merged:", len(rend), "renditions", sum(len(a) for a in Y), "windows")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
