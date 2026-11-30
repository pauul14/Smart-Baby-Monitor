"""Python bridge to the firmware feature extractor (src/audio/features.c via tools/host/feat_cli.c).

The C code is compiled with PlatformIO's MinGW gcc using SSE single precision and
-ffp-contract=off so host features match the Cortex-M4 FPU computation.
"""
from __future__ import annotations

import os
import pathlib
import struct
import subprocess

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[1]
PIO_HOME = pathlib.Path(os.environ.get("PLATFORMIO_CORE_DIR", pathlib.Path.home() / ".platformio"))
GCC = PIO_HOME / "packages" / "toolchain-gccmingw32" / "bin" / "gcc.exe"
EXE = ROOT / ".pio" / "host" / "feat_cli.exe"
SRCS = [ROOT / "tools" / "host" / "feat_cli.c", ROOT / "src" / "audio" / "features.c"]
FEAT_DIM = 72
NMEL = 32
FS = 16000


def build(force: bool = False) -> pathlib.Path:
    newest = max(p.stat().st_mtime for p in SRCS + [ROOT / "src" / "audio" / "features.h"])
    if force or not EXE.exists() or EXE.stat().st_mtime < newest:
        EXE.parent.mkdir(parents=True, exist_ok=True)
        env = {**os.environ, "PATH": str(GCC.parent) + os.pathsep + os.environ["PATH"]}
        subprocess.run([str(GCC), "-std=gnu11", "-O2", "-Wall", "-Wextra", "-Werror", "-msse2", "-mfpmath=sse",
                        "-ffp-contract=off", "-I", str(ROOT / "src" / "audio"), *map(str, SRCS), "-lm", "-o", str(EXE)],
                       check=True, env=env)
    return EXE


class Extractor:
    def __init__(self, frames: bool = False):
        exe = build()
        env = {**os.environ, "PATH": str(GCC.parent) + os.pathsep + os.environ["PATH"]}
        self.p = subprocess.Popen([str(exe)] + (["--frames"] if frames else []), stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, env=env)
        self.frames = frames

    def __call__(self, pcm: np.ndarray) -> np.ndarray:
        x = np.ascontiguousarray(pcm, dtype="<i2")
        if x.size == 0:
            return np.zeros((0, FEAT_DIM), np.float32)
        self.p.stdin.write(struct.pack("<I", x.size) + x.tobytes())
        self.p.stdin.flush()
        (n,) = struct.unpack("<I", self.p.stdout.read(4))
        width = NMEL + 4 if self.frames else FEAT_DIM
        buf = self.p.stdout.read(4 * n * width)
        return np.frombuffer(buf, dtype="<f4").reshape(n, width).copy()

    def close(self):
        if self.p.poll() is None:
            self.p.stdin.write(struct.pack("<I", 0))
            self.p.stdin.close()
            self.p.wait(timeout=10)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()
