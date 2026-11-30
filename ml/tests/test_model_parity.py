"""Parity: the firmware inference code (src/audio/cry_model.c, compiled for the host) must
reproduce the Python model on real validation features. Skipped until ml/train.py has run."""
import json
import os
import pathlib
import struct
import subprocess
import sys

import numpy as np
import pytest

ML = pathlib.Path(__file__).resolve().parents[1]
ROOT = ML.parent
sys.path.insert(0, str(ML))
import featlib  # noqa: E402

MODEL = ML / "models" / "model.json"
VAL = ML / "data" / "cache" / "features_val.npz"


def python_prob(p, X):
    z = (X.astype(np.float32) - np.array(p["mean"], np.float32)) / np.array(p["scale"], np.float32)
    if p["hidden"]:
        h = np.maximum(z @ np.array(p["W1"], np.float32).T + np.array(p["b1"], np.float32), 0)
        a = h @ np.array(p["w2"], np.float32) + p["b2"]
    else:
        a = z @ np.array(p["w2"], np.float32) + p["b2"]
    return 1 / (1 + np.exp(-a))


@pytest.mark.skipif(not (MODEL.exists() and VAL.exists()), reason="train the model first")
def test_c_inference_matches_python():
    p = json.loads(MODEL.read_text())
    hdr = (ROOT / "src" / "audio" / "cry_model_data.h").read_text()
    assert p["model_id"] in hdr, "exported header does not belong to model.json"
    exe = ROOT / ".pio" / "host" / "model_cli.exe"
    env = {**os.environ, "PATH": str(featlib.GCC.parent) + os.pathsep + os.environ["PATH"]}
    subprocess.run([str(featlib.GCC), "-std=gnu11", "-O2", "-Wall", "-Werror", "-msse2", "-mfpmath=sse",
                    "-ffp-contract=off", "-I", str(ROOT / "src" / "audio"), str(ROOT / "tools" / "host" / "model_cli.c"),
                    str(ROOT / "src" / "audio" / "cry_model.c"), "-lm", "-o", str(exe)], check=True, env=env)
    X = np.load(VAL)["X"][:2000].astype("<f4")
    out = subprocess.run([str(exe)], input=struct.pack("<I", len(X)) + X.tobytes(), capture_output=True, env=env,
                         check=True).stdout
    c = np.frombuffer(out, "<f4")
    py = python_prob(p, X)
    assert np.max(np.abs(c - py)) < 1e-4
    thr = p["threshold"]
    assert np.mean((c >= thr) == (py >= thr)) > 0.999
