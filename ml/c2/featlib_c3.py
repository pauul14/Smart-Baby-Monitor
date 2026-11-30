"""Host bridge to the C3 extractor (src/cand_c3/features_c3.c = baseline features.c with the relative voicing gate),
same protocol as ml/featlib.py. Never touches the baseline executable."""
from __future__ import annotations

import os
import subprocess

import featlib

SRCS = [featlib.ROOT / "tools" / "host" / "feat_cli.c", featlib.ROOT / "src" / "cand_c3" / "features_c3.c"]
EXE = featlib.ROOT / ".pio" / "host" / "feat_cli_c3.exe"


def build(force: bool = False):
    newest = max(p.stat().st_mtime for p in SRCS + [featlib.ROOT / "src" / "audio" / "features.h"])
    if force or not EXE.exists() or EXE.stat().st_mtime < newest:
        EXE.parent.mkdir(parents=True, exist_ok=True)
        env = {**os.environ, "PATH": str(featlib.GCC.parent) + os.pathsep + os.environ["PATH"]}
        subprocess.run([str(featlib.GCC), "-std=gnu11", "-O2", "-Wall", "-Wextra", "-Werror", "-msse2", "-mfpmath=sse",
                        "-ffp-contract=off", "-I", str(featlib.ROOT / "src" / "audio"), *map(str, SRCS), "-lm", "-o",
                        str(EXE)], check=True, env=env)
    return EXE


class Extractor(featlib.Extractor):
    def __init__(self, frames: bool = False):
        exe = build()
        env = {**os.environ, "PATH": str(featlib.GCC.parent) + os.pathsep + os.environ["PATH"]}
        self.p = subprocess.Popen([str(exe)] + (["--frames"] if frames else []), stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, env=env)
        self.frames = frames
