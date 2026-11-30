"""Parity for candidate pipelines (C2 = BMFEAT1 + new weights, C3 = BMFEAT2 extractor + new weights).

- The firmware inference code exactly as env:netmute_<cand> compiles it (src/cand_<cand>/cry_model_<cand>.c = the
  UNCHANGED src/audio/cry_model.c + candidate weights) reproduces the Python model on that candidate's validation
  features; the header carries the selected threshold and confirmation rule.
- C3 extractor (src/cand_c3/features_c3.c) equals the frozen extractor except the voicing feature columns 66/67,
  and is deterministic.
- The baseline freeze record is untouched by any candidate work.
Skipped per candidate until it has been exported."""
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
sys.path.insert(0, str(ML / "c2"))
import featlib  # noqa: E402
from test_model_parity_helper import prob  # noqa: E402


def _paths(c):
    return (ML / "c2" / f"model_{c}.json", ROOT / "src" / f"cand_{c}" / f"cry_model_data_{c}.h",
            ROOT / "src" / f"cand_{c}" / f"cry_model_{c}.c", ML / "data" / c / "val.npz")


@pytest.mark.parametrize("cand", ["c2", "c3"])
def test_candidate_c_inference_matches_python(cand):
    model, hdr, src, val = _paths(cand)
    if not (model.exists() and hdr.exists() and src.exists() and val.exists()):
        pytest.skip(f"{cand} not exported")
    p = json.loads(model.read_text())
    h = hdr.read_text()
    assert p["model_id"] in h
    assert f'#define BM_MODEL_THRESHOLD {p["threshold"]:.2f}f' in h
    assert f'#define BM_MODEL_CONFIRM_K {p["confirm_k"]}u' in h and f'#define BM_MODEL_CONFIRM_N {p["confirm_n"]}u' in h
    exe = ROOT / ".pio" / "host" / f"model_cli_{cand}.exe"
    exe.parent.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "PATH": str(featlib.GCC.parent) + os.pathsep + os.environ["PATH"]}
    subprocess.run([str(featlib.GCC), "-std=gnu11", "-O2", "-Wall", "-Werror", "-msse2", "-mfpmath=sse",
                    "-ffp-contract=off", "-I", str(ROOT / "src" / "audio"), str(ROOT / "tools" / "host" / "model_cli.c"),
                    str(src), "-lm", "-o", str(exe)], check=True, env=env)
    X = np.load(val)["X"].astype("<f4")
    out = subprocess.run([str(exe)], input=struct.pack("<I", len(X)) + X.tobytes(), capture_output=True, env=env,
                         check=True).stdout
    c = np.frombuffer(out, "<f4")
    py = prob(p, X)
    assert np.max(np.abs(c - py)) < 1e-4
    assert np.mean((c >= p["threshold"]) == (py >= p["threshold"])) > 0.999


def _signal():
    rng = np.random.default_rng(3)
    t = np.arange(16000 * 6) / 16000
    burst = (np.sin(2 * np.pi * 420 * t) + 0.5 * np.sin(2 * np.pi * 840 * t)) * (np.sin(2 * np.pi * 0.7 * t) > 0)
    x = 0.004 * burst + 0.002 * rng.normal(size=len(t))           # faint harmonic bursts over noise (~ -50 dBFS)
    return (np.clip(x, -1, 0.999) * 32768).astype(np.int16)


def test_c3_extractor_differs_only_in_voicing_and_is_deterministic():
    import featlib_c3
    pcm = _signal()
    with featlib.Extractor() as a, featlib_c3.Extractor() as b:
        A, B1, B2 = a(pcm), b(pcm), b(pcm)
    assert A.shape == B1.shape and np.array_equal(B1, B2)
    other = [i for i in range(A.shape[1]) if i not in (66, 67)]
    assert np.array_equal(A[:, other], B1[:, other])
    assert B1[:, 66].sum() > A[:, 66].sum()       # faint voiced frames below -12 nats are now counted


def test_baseline_freeze_untouched_by_candidates():
    r = subprocess.run([sys.executable, str(ML / "freeze.py"), "--verify"], capture_output=True, text=True)
    assert r.returncode == 0 and "FROZEN OK" in r.stdout
