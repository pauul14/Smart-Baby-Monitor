"""Run every offline check and record the results (no hardware, no network beyond loopback).

  1. host C unit tests of src/core (MinGW gcc from PlatformIO) + C->JSON sample
  2. backend pytest (API, alert logic, C/backend JSON contract)
  3. tool unit tests (tests/tools)
  4. ML pipeline unit tests (ml/tests), if present
  5. cppcheck static analysis of src/ (project code only)
  6. PlatformIO firmware builds (every env in platformio.ini) + sizes + SHA-256
  7. loopback TLS backend self-test
Writes evidence/offline/offline_checks_<UTC>.json and offline_checks_latest.json.

Usage: .venv\\Scripts\\python tools\\run_offline_checks.py [--skip-build]
"""
from __future__ import annotations

import argparse
import configparser
import datetime as dt
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
PIO_HOME = pathlib.Path(os.environ.get("PLATFORMIO_CORE_DIR", pathlib.Path.home() / ".platformio"))
MINGW = PIO_HOME / "packages" / "toolchain-gccmingw32" / "bin"
PIO = PIO_HOME / "penv" / "Scripts" / "pio.exe"
CPPCHECK = PIO_HOME / "packages" / "tool-cppcheck" / "cppcheck.exe"
PY = sys.executable


_HOME_FORMS = sorted({str(pathlib.Path.home()), str(pathlib.Path.home()).replace("\\", "/"),
                      os.path.expandvars("%TEMP%").split("\\AppData")[0] if os.name == "nt" else ""} - {""},
                     key=len, reverse=True)


def redact(text: str) -> str:
    """Evidence is published: replace the Windows profile path (contains a personal name)."""
    for h in _HOME_FORMS:
        text = text.replace(h, "%USERPROFILE%")
    return text


def run(name, cmd, results, env=None, cwd=ROOT, timeout=900):
    print(f"== {name}")
    e = {**os.environ, **(env or {})}
    p = subprocess.run(cmd, cwd=cwd, env=e, capture_output=True, text=True, timeout=timeout)
    out = redact(p.stdout + p.stderr)
    tail = "\n".join(out.strip().splitlines()[-12:])
    print(tail)
    results[name] = {"rc": p.returncode, "pass": p.returncode == 0, "tail": tail}
    return p, out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-build", action="store_true")
    a = ap.parse_args()
    res: dict = {}
    host = ROOT / ".pio" / "host"
    host.mkdir(parents=True, exist_ok=True)
    sample = host / "sample_telemetry.json"
    exe = host / "test_core.exe"
    core = sorted(str(p.relative_to(ROOT)) for p in (ROOT / "src" / "core").glob("*.c"))
    gcc_env = {"PATH": str(MINGW) + os.pathsep + os.environ["PATH"]}
    p, _ = run("host_c_build", [str(MINGW / "gcc.exe"), "-std=gnu11", "-O2", "-Wall", "-Wextra", "-Werror",
                                "-Wno-unused-parameter", "-ffp-contract=off", "-Isrc/core", "-Isrc/common",
                                "tests/host/test_core.c", *core, "src/common/mini_printf.c", "-lm", "-o", str(exe)],
               res, env=gcc_env)
    if p.returncode == 0:
        run("host_c_tests", [str(exe), str(sample)], res, env=gcc_env)
    for extra in sorted((ROOT / "tests" / "host").glob("test_*.c")):
        if extra.name == "test_core.c":
            continue
        # additional host tests declare their sources in a first-line comment: // SOURCES: a.c b.c
        first = extra.read_text(encoding="utf-8").splitlines()[0]
        srcs = first.split("SOURCES:", 1)[1].split() if "SOURCES:" in first else []
        exe2 = host / (extra.stem + ".exe")
        p, _ = run(f"host_build_{extra.stem}", [str(MINGW / "gcc.exe"), "-std=gnu11", "-O2", "-Wall", "-Wextra",
                                                "-Werror", "-Wno-unused-parameter", "-ffp-contract=off",
                                                "-Isrc/core", "-Isrc/common", "-Isrc/audio", str(extra), *srcs,
                                                "-lm", "-o", str(exe2)], res, env=gcc_env)
        if p.returncode == 0:
            run(f"host_{extra.stem}", [str(exe2)], res, env=gcc_env)

    run("backend_pytest", [PY, "-m", "pytest", "-q", "backend/tests"], res, env={"BM_SAMPLE_JSON": str(sample)})
    run("tool_tests", [PY, "-m", "pytest", "-q", "tests/tools"], res)
    run("net_tls_host_tests", [PY, "-m", "pytest", "-q", "tests/net"], res, timeout=1800)
    if (ROOT / "ml" / "tests").exists():
        run("ml_tests", [PY, "-m", "pytest", "-q", "ml/tests"], res, timeout=1800)

    if CPPCHECK.exists():
        p, out = run("cppcheck", [str(CPPCHECK), "--enable=warning,style,performance,portability",
                                  "--inline-suppr", "--std=c11", "--language=c", "--quiet",
                                  "--suppress=missingIncludeSystem", "--suppress=unusedFunction",
                                  "-Isrc/core", "-Isrc/common", "-Isrc/bsp", "-Iinclude",
                                  "--template={file}:{line}: {severity}: {message} [{id}]", "src"], res)
        findings = [l for l in out.splitlines() if re.search(r": (error|warning|style|performance|portability):", l)]
        res["cppcheck"]["findings"] = findings
        res["cppcheck"]["pass"] = p.returncode == 0 and not any(": error:" in f for f in findings)

    if not a.skip_build:
        cfg = configparser.ConfigParser()
        cfg.read(ROOT / "platformio.ini")
        envs = [s.split(":", 1)[1] for s in cfg.sections() if s.startswith("env:")]
        for env_name in envs:
            p, out = run(f"pio_build_{env_name}", [str(PIO), "run", "-e", env_name], res, timeout=1800)
            elf = ROOT / ".pio" / "build" / env_name / "firmware.elf"
            if p.returncode == 0 and elf.exists():
                mem = re.findall(r"^\s+(FLASH|RAM|CCMRAM):\s+(\d+ \w?B)\s+(\d+ \w?B)", out, flags=re.M)
                warn = [l for l in out.splitlines() if "warning:" in l and "FrameworkHAL" not in l]
                res[f"pio_build_{env_name}"].update({
                    "elf_sha256": hashlib.sha256(elf.read_bytes()).hexdigest(),
                    "memory": {m[0]: {"used": m[1], "size": m[2]} for m in mem},
                    "project_warnings": warn[:50]})

    run("backend_tls_selftest", [PY, "tools/selftest_backend_tls.py"], res, timeout=300)

    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    summary = {"utc": stamp, "all_pass": all(v["pass"] for v in res.values()), "results": res,
               "note": "Offline checks only (synthetic inputs where data is needed); not hardware evidence."}
    outd = ROOT / "evidence" / "offline"
    outd.mkdir(parents=True, exist_ok=True)
    for name in (f"offline_checks_{stamp}.json", "offline_checks_latest.json"):
        (outd / name).write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print("\nSUMMARY:", {k: v["pass"] for k, v in res.items()})
    print("ALL PASS" if summary["all_pass"] else "SOME CHECKS FAILED")
    return 0 if summary["all_pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
