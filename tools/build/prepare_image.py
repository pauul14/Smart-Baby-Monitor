"""Record the exact image a batch will upload (hashes + flash map only; no secrets).

Reads .pio/build/<env>/firmware.elf, derives the flash load range from the ELF program headers
(PT_LOAD segments with a flash LMA), maps it to STM32F407 sectors, stores a local copy of the ELF/BIN
under evidence/hardware/images/ (git-ignored: a provisioned image contains Wi-Fi credentials and the
device token) and writes evidence/hardware/prepared_<batch>.json, which upload_guard.py (G3) checks.

Usage:  python tools/build/prepare_image.py --batch HW-03 --env netfeat [--max-sector 5]
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import pathlib
import struct
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
FLASH = 0x08000000
# STM32F407 1 MB: sectors 0-3 16 KiB, 4 64 KiB, 5-11 128 KiB
SECTORS = [(i, FLASH + i * 0x4000, 0x4000) for i in range(4)] + [(4, 0x08010000, 0x10000)] + \
          [(i, 0x08020000 + (i - 5) * 0x20000, 0x20000) for i in range(5, 12)]


def flash_segments(elf: bytes) -> list[tuple[int, int]]:
    """(start LMA, file size) of PT_LOAD segments that occupy flash (32-bit little-endian ELF)."""
    if elf[:4] != b"\x7fELF" or elf[4] != 1 or elf[5] != 1:
        raise ValueError("not a 32-bit little-endian ELF")
    phoff, = struct.unpack_from("<I", elf, 28)
    phentsize, phnum = struct.unpack_from("<HH", elf, 42)
    out = []
    for i in range(phnum):
        p_type, _off, _va, pa, filesz, _memsz, _fl, _al = struct.unpack_from("<8I", elf, phoff + i * phentsize)
        if p_type == 1 and filesz and FLASH <= pa < FLASH + 0x100000:
            out.append((pa, filesz))
    return out


def sector_span(lo: int, hi_incl: int) -> list[int]:
    return [n for n, base, size in SECTORS if base <= hi_incl and base + size - 1 >= lo]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", required=True)
    ap.add_argument("--env", required=True)
    ap.add_argument("--max-sector", type=int, default=5)
    a = ap.parse_args()
    bdir = ROOT / ".pio" / "build" / a.env
    elf_b = (bdir / "firmware.elf").read_bytes()
    bin_b = (bdir / "firmware.bin").read_bytes()
    segs = flash_segments(elf_b)
    lo = min(s for s, _ in segs)
    hi = max(s + n for s, n in segs) - 1
    secs = sector_span(lo, hi)
    if lo != FLASH or hi - lo + 1 != len(bin_b):
        sys.exit(f"STOP: ELF flash range 0x{lo:08X}-0x{hi:08X} does not match firmware.bin ({len(bin_b)} B)")
    if max(secs) > a.max_sector:
        sys.exit(f"STOP: image reaches sector {max(secs)} (> {a.max_sector}) - needs re-review")
    elf_sha = hashlib.sha256(elf_b).hexdigest()
    bin_sha = hashlib.sha256(bin_b).hexdigest()
    erase_hi = max(base + size - 1 for n, base, size in SECTORS if n in secs)
    img = ROOT / "evidence" / "hardware" / "images"
    img.mkdir(parents=True, exist_ok=True)
    tag = f"prepared_{a.env}_{elf_sha[:12]}"
    (img / f"{tag}.elf").write_bytes(elf_b)
    (img / f"{tag}.bin").write_bytes(bin_b)
    rec = {
        "batch": a.batch, "env": a.env,
        "prepared_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "elf_sha256": elf_sha, "bin_sha256": bin_sha, "bin_bytes": len(bin_b),
        "flash_load": f"0x{lo:08X}-0x{hi:08X}", "sectors": secs,
        "erase_span": f"0x{FLASH:08X}-0x{erase_hi:08X}",
        "local_copy": f"evidence/hardware/images/{tag}.elf (+ .bin) - git-ignored, contains credentials",
        "note": "hashes and map only; the image itself is never published",
    }
    out = ROOT / "evidence" / "hardware" / f"prepared_{a.batch}.json"
    out.write_text(json.dumps(rec, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(rec, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
