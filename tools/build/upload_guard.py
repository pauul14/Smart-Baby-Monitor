"""PlatformIO pre-script: refuse any upload that is not covered by an approved batch.

The upload proceeds only if ALL hold (fail closed):
  G1 environment variable BM_APPROVED_BATCH names a batch in BATCH_ENVS, and the
     current PlatformIO environment is permitted by that batch;
  G2 evidence/hardware/preflight_latest.json exists (written only by a PASS of
     tools/hw/probe_readonly.py) and is at most MAX_AGE_S old;
  G3 for batches in PIN_REQUIRED: the ELF about to be uploaded has exactly the SHA-256 recorded in
     evidence/hardware/prepared_<batch>.json (the image the user reviewed). A rebuild changes the
     hash (__DATE__/__TIME__ are embedded), so it is refused rather than silently uploaded.
Before uploading it records the ELF SHA-256 and the decision in
evidence/hardware/upload_<UTC>.json. Building (`pio run`) is never affected.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import pathlib

MAX_AGE_S = 20 * 60
BATCH_ENVS = {"HW-01": {"proof"}, "HW-02": {"main"}, "HW-03": {"netfeat", "netmute"}, "HW-04": {"netmute"}, "HW-08": {"netfeat_c3"},
              "TEST-NOHW": {"guardtest"}}   # guardtest "uploads" with a no-op echo (no hardware)
# preflight profile each batch requires (tools/hw/probe_readonly.py --expect ...)
BATCH_PROFILE = {"HW-01": "erased", "HW-02": "proof-hw01", "HW-03": "main-hw02", "HW-04": "netmute-hw03", "HW-08": "netmute-hw04",
                 "TEST-NOHW": None}
PIN_REQUIRED = {"HW-03", "HW-04", "HW-08"}


def check_pin(batch: str | None, env_name: str, elf_sha256: str | None, pin: dict | None) -> tuple[bool, str]:
    if batch not in PIN_REQUIRED:
        return True, "ok"
    if not pin:
        return False, f"G3: no prepared_{batch}.json image pin"
    if pin.get("env") != env_name:
        return False, f"G3: pin is for env '{pin.get('env')}', not '{env_name}'"
    if not elf_sha256 or pin.get("elf_sha256") != elf_sha256:
        return False, "G3: ELF differs from the reviewed image (rebuilt?) - re-review needed"
    return True, "ok"


def decide(batch: str | None, env_name: str, preflight: dict | None, now: dt.datetime) -> tuple[bool, str]:
    if not batch or batch not in BATCH_ENVS:
        return False, "G1: BM_APPROVED_BATCH not set to an approved batch id"
    if env_name not in BATCH_ENVS[batch]:
        return False, f"G1: batch {batch} does not cover env '{env_name}'"
    if not preflight:
        return False, "G2: no PASS preflight (run tools/hw/probe_readonly.py)"
    if preflight.get("synthetic") and batch != "TEST-NOHW":
        return False, "G2: synthetic (test) preflight cannot authorise a hardware batch"
    want = BATCH_PROFILE.get(batch, "missing")
    if want is not None and preflight.get("profile", "erased") != want:
        return False, f"G2: batch {batch} needs a '{want}' preflight, got '{preflight.get('profile', 'erased')}'"
    try:
        t = dt.datetime.fromisoformat(preflight["utc"])
    except (KeyError, ValueError):
        return False, "G2: preflight record unreadable"
    age = (now - t).total_seconds()
    if not (0 <= age <= MAX_AGE_S):
        return False, f"G2: preflight is {age:.0f} s old (max {MAX_AGE_S})"
    return True, "ok"


def _guard(source, target, env):  # noqa: ARG001 - SCons signature
    root = pathlib.Path(env.subst("$PROJECT_DIR"))
    pf = root / "evidence" / "hardware" / "preflight_latest.json"
    preflight = json.loads(pf.read_text(encoding="utf-8")) if pf.exists() else None
    now = dt.datetime.now(dt.timezone.utc)
    env_name = env.subst("$PIOENV")
    batch = os.environ.get("BM_APPROVED_BATCH")
    ok, why = decide(batch, env_name, preflight, now)
    elf = pathlib.Path(env.subst("$BUILD_DIR")) / "firmware.elf"
    elf_sha = hashlib.sha256(elf.read_bytes()).hexdigest() if elf.exists() else None
    pin_file = root / "evidence" / "hardware" / f"prepared_{batch}.json"
    pin = json.loads(pin_file.read_text(encoding="utf-8")) if batch and pin_file.exists() else None
    if ok:
        ok, why = check_pin(batch, env_name, elf_sha, pin)
    rec = {"utc": now.isoformat(timespec="seconds"), "env": env_name, "batch": batch, "allowed": ok, "reason": why,
           "elf_sha256": elf_sha, "pin": pin, "preflight": preflight}
    stamp = now.strftime('%Y%m%dT%H%M%SZ')
    out = root / "evidence" / "hardware" / f"upload_{stamp}.json"
    if ok and elf.exists():
        # archive the exact uploaded image so a later preflight can compare bytes
        img = root / "evidence" / "hardware" / "images"
        img.mkdir(parents=True, exist_ok=True)
        tag = f"{env_name}_{stamp}_{rec['elf_sha256'][:12]}"
        (img / f"{tag}.elf").write_bytes(elf.read_bytes())
        binf = elf.with_suffix(".bin")
        if binf.exists():
            (img / f"{tag}.bin").write_bytes(binf.read_bytes())
        rec["archived_as"] = f"images/{tag}.elf"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rec, indent=2) + "\n", encoding="utf-8")
    if not ok:
        print(f"UPLOAD REFUSED by upload_guard: {why}")
        env.Exit(1)
    print(f"upload_guard: allowed ({batch}, env {env_name}, elf {rec['elf_sha256'][:16]}...)")


try:
    Import("env")  # noqa: F821 - provided by SCons when run as a PlatformIO extra script
    env.AddPreAction("upload", _guard)  # noqa: F821
except NameError:
    pass  # imported by unit tests
