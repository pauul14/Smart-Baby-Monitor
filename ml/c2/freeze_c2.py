"""Freeze record for candidate pipeline C2 (separate from the baseline record ml/models/frozen.json, which is never
written here). Hashes everything that determines a C2 decision on the board or in its evaluation.

Usage: .venv\\Scripts\\python ml\\c2\\freeze_c2.py [--verify]
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import pathlib
import sys

ML = pathlib.Path(__file__).resolve().parents[1]
ROOT = ML.parent
CAND = os.environ.get("CAND", "c2")
FILES = (["src/audio/features.c"] if CAND == "c2" else ["src/cand_c3/features_c3.c", "ml/c2/featlib_c3.py"]) + [
    "src/audio/features.h", "src/audio/cry_model.c", "src/audio/cry_model.h",
    f"src/cand_{CAND}/cry_model_data_{CAND}.h", f"src/cand_{CAND}/cry_model_{CAND}.c", "src/core/logic.c", "src/app/app.h",
    "src/app/task_monitor.c", f"ml/c2/model_{CAND}.json", "ml/c2/sim.py", "ml/c2/build.py", "ml/c2/select_c2.py",
    "ml/c2/train_c2.py", "ml/c2/BENCHMARK.md", "ml/manifest/splits.json", "ml/audio_io.py"]
OUT = ML / "c2" / f"frozen_{CAND}.json"


def hashes():
    return {f: hashlib.sha256((ROOT / f).read_bytes()).hexdigest() for f in FILES}


def main() -> int:
    if "--verify" in sys.argv:
        if not OUT.exists():
            print(f"{CAND.upper()} NOT FROZEN")
            return 2
        rec = json.loads(OUT.read_text())
        diff = [f for f, h in hashes().items() if rec["files"].get(f) != h]
        print(f"{CAND.upper()} FROZEN OK" if not diff else f"{CAND.upper()} CHANGED SINCE FREEZE: {diff}")
        return 0 if not diff else 1
    m = json.loads((ML / "c2" / f"model_{CAND}.json").read_text())
    rec = {"utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "pipeline": CAND.upper(),
           "model_id": m["model_id"], "threshold": m["threshold"], "confirm_k": m["confirm_k"],
           "confirm_n": m["confirm_n"], "feature_version": m["feature_version"], "hidden": m["hidden"],
           "note": "PROVISIONAL candidate; baseline cry-a021629081 record (ml/models/frozen.json) unchanged",
           "files": hashes()}
    OUT.write_text(json.dumps(rec, indent=2) + "\n")
    print(json.dumps({k: v for k, v in rec.items() if k != "files"}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
