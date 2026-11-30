"""Freeze the cry pipeline before independent testing.

Records SHA-256 of everything that determines a decision: feature code, model code,
exported model header, model.json, split file, training script and the firmware's
confirmation constants. evaluate_test.py and the hardware evaluation refuse to run if
any hash changed. If test evidence is ever used for tuning, a NEW independent test
set must be collected (record it in ml/reports/freeze_log.md).

Usage: .venv\\Scripts\\python ml\\freeze.py [--verify]
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import pathlib
import sys

ML = pathlib.Path(__file__).resolve().parent
ROOT = ML.parent
FILES = ["src/audio/features.c", "src/audio/features.h", "src/audio/cry_model.c", "src/audio/cry_model_data.h",
         "src/core/logic.c", "src/app/app.h", "ml/models/model.json", "ml/manifest/splits.json", "ml/train.py",
         "ml/build_features.py", "ml/audio_io.py"]
OUT = ML / "models" / "frozen.json"


def hashes():
    return {f: hashlib.sha256((ROOT / f).read_bytes()).hexdigest() for f in FILES}


def main() -> int:
    if "--verify" in sys.argv:
        if not OUT.exists():
            print("NOT FROZEN")
            return 2
        frozen = json.loads(OUT.read_text())
        diff = [f for f, h in hashes().items() if frozen["files"].get(f) != h]
        print("FROZEN OK" if not diff else f"CHANGED SINCE FREEZE: {diff}")
        return 0 if not diff else 1
    model = json.loads((ML / "models" / "model.json").read_text())
    rec = {"utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "model_id": model["model_id"],
           "threshold": model["threshold"], "files": hashes()}
    OUT.write_text(json.dumps(rec, indent=2) + "\n")
    print(json.dumps(rec, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
