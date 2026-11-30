"""Read-only identification of the connected RT-Spark through the onboard ST-LINK (HW-01 step B).

Fails closed: the result is PASS only if every condition below holds; anything
missing, unparsable or unexpected is STOP.
  P1 exactly one serial port with the ST-LINK VCP VID:PID 0483:374B
  P2 OpenOCD exit code 0
  P3 required reads parsed: DBGMCU_IDCODE (1 word), flash size (1 half-word),
     unique ID (3 words), flash header 0x08000000 (exactly 4 words)
  P4 device ID 0x413 (STM32F405/407/415/417)
  P5 flash size 1024 KB
  P6 the 16-byte header sample at 0x08000000 reads FFFFFFFF x4. This is only a
     sample consistent with the recorded erase baseline; it does NOT prove that
     the whole previously erased region (sectors 0-5) is still blank.
Option bytes (0x1FFFC000, 2 words) are recorded when readable; informational only.

OpenOCD is run with `init` and memory reads only (no reset, no halt, no flash
command). Side effects that ARE part of this step: the stock target/stm32f4x.cfg
'examine-end' handler writes DBGMCU_CR |= DBG_SLEEP|DBG_STOP|DBG_STANDBY (0x7) and
DBGMCU_APB1_FZ |= DBG_IWDG_STOP|DBG_WWDG_STOP (0x1800). These debug-domain
registers are temporary (reset by power-on reset).

On PASS the script writes evidence/hardware/preflight_latest.json, which the
upload guard (tools/build/upload_guard.py) requires; on STOP it deletes it.

Profiles (--expect):
  erased     (HW-01) P6 = 16-byte header sample at 0x08000000 reads FFFFFFFF x4.
  proof-hw01 (HW-02) the HW-01 proof firmware must be recognised instead:
     P6a initial SP word = 0x20020000 (_estack of the linker script)
     P6b reset vector is a Thumb address inside the proof image (0x08000000..0x080048E7)
     P6c read-only dump of 0x08000000 + 18,664 B (OpenOCD dump_image, host file only)
         contains the build markers seen in the HW-01 serial banner:
         "bm-proof", "0.1.0", "Nov 18 2026", "20:11:03"
     P6d 16-byte header samples at sector 2 (0x08008000) and sector 3 (0x0800C000)
         read FFFFFFFF x4 (samples only, consistent with the erase baseline; they are not
         blank checks). Any unexpected content stops the batch before it is erased.

  netmute-hw03 (HW-04) the HW-03 netmute image (ELF 7542b19e..., BIN bc54c3e6..., 171,100 B) must be installed:
     P6a archived HW-03 image present; P6b read-only dump of 0x08000000 + 171,100 B equals it byte for byte;
     P6c 16-byte header sample at sector 6 (0x08040000) reads FFFFFFFF x4 (sample, not a blank check).

  netmute-hw04 (HW-05, no upload) the HW-04 image (ELF 63b2be03..., BIN 9af524a4..., 172,460 B) must be installed:
     P6a archived HW-04 image present (BIN sha256 9af524a4...); P6b read-only dump of 0x08000000 + 172,460 B equals it
     byte for byte; P6c 16-byte header sample at sector 6 (0x08040000) reads FFFFFFFF x4 (sample, not a blank check).

  netfeat-hw08 (HW-09 proposal, no upload) the HW-08 capture image netfeat_c3 (ELF c0518509..., BIN 250d29d5...,
     173,160 B, archived by the upload guard at the HW-08 upload) must still be installed: P6a archive present with the
     pinned BIN sha256; P6b read-only dump of 0x08000000 + 173,160 B equals it byte for byte; P6c 16-byte header
     sample at sector 6 (0x08040000) reads FFFFFFFF x4 (sample, not a blank check). A PASS does not authorise any
     upload: no upload batch accepts this profile (tools/build/upload_guard.py BATCH_PROFILE).

Usage: python tools/hw/probe_readonly.py [--expect erased|proof-hw01|main-hw02|netmute-hw03|netmute-hw04|netfeat-hw08]
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import pathlib
import re
import sys

from common import OPENOCD, OPENOCD_SCRIPTS, ROOT, evidence_dir, list_stlink_ports, redact, run, write_json

READS = [
    ("idcode", "mdw 0xE0042000", "e0042000", 1),
    ("flash_size", "mdh 0x1FFF7A22", "1fff7a22", 1),
    ("uid", "mdw 0x1FFF7A10 3", "1fff7a10", 3),
    ("flash_head", "mdw 0x08000000 4", "08000000", 4),
    ("option_bytes", "mdw 0x1FFFC000 2", "1fffc000", 2),
]
EXTRA_READS = {"proof-hw01": [("sector2_head", "mdw 0x08008000 4", "08008000", 4),
                               ("sector3_head", "mdw 0x0800C000 4", "0800c000", 4)],
               "main-hw02": [("sector4_head", "mdw 0x08010000 4", "08010000", 4),
                             ("sector5_head", "mdw 0x08020000 4", "08020000", 4)],
               "netmute-hw03": [("sector6_head", "mdw 0x08040000 4", "08040000", 4)],
               "netmute-hw04": [("sector6_head", "mdw 0x08040000 4", "08040000", 4)],
               "netfeat-hw08": [("sector6_head", "mdw 0x08040000 4", "08040000", 4)]}
# HW-03: the exact HW-02 image archived by the upload guard (byte-for-byte comparison)
MAIN_HW02_BIN = ROOT / "evidence" / "hardware" / "images" / "main_20261118T133259Z_04251d5d96dd.bin"
# HW-04: the exact HW-03 netmute image archived by the upload guard at the HW-03 upload (BIN sha256 bc54c3e6...)
NETMUTE_HW03_BIN = ROOT / "evidence" / "hardware" / "images" / "netmute_20261119T081215Z_7542b19ee56f.bin"
# HW-05: the exact HW-04 image archived by the upload guard at the HW-04 upload (BIN sha256 9af524a4...)
NETMUTE_HW04_BIN = ROOT / "evidence" / "hardware" / "images" / "netmute_20261119T133852Z_63b2be0321d4.bin"
NETMUTE_HW04_SHA256 = "9af524a4a9dc1bd6e05c16907c8b2a0b8d87d9746d06d4fa45759924ab58e0a7"
# HW-09 proposal (no upload): the exact HW-08 netfeat_c3 capture image archived by the upload guard at the HW-08 upload
NETFEAT_HW08_BIN = ROOT / "evidence" / "hardware" / "images" / "netfeat_c3_20261120T071046Z_c0518509ef0a.bin"
NETFEAT_HW08_SHA256 = "250d29d52176c379fad388670269a1ef4c6ac916fea112ae63899627481113b5"
REQUIRED = ("idcode", "flash_size", "uid", "flash_head")
PROOF_IMAGE_BYTES = 18664                       # HW-01 image span 0x08000000-0x080048E7
PROOF_MARKERS = (b"bm-proof", b"0.1.0", b"Nov 18 2026", b"20:11:03")
PREFLIGHT = ROOT / "evidence" / "hardware" / "preflight_latest.json"
LINE = re.compile(r"^0x([0-9a-fA-F]{8}):((?:\s+[0-9a-fA-F]+)+)\s*$", re.M)


DUMP_BYTES = {"proof-hw01": lambda: PROOF_IMAGE_BYTES,
              "main-hw02": lambda: MAIN_HW02_BIN.stat().st_size if MAIN_HW02_BIN.exists() else 0,
              "netmute-hw03": lambda: NETMUTE_HW03_BIN.stat().st_size if NETMUTE_HW03_BIN.exists() else 0,
              "netmute-hw04": lambda: NETMUTE_HW04_BIN.stat().st_size if NETMUTE_HW04_BIN.exists() else 0,
              "netfeat-hw08": lambda: NETFEAT_HW08_BIN.stat().st_size if NETFEAT_HW08_BIN.exists() else 0}


def reads_for(profile: str):
    return READS + EXTRA_READS.get(profile, [])


def openocd_cmd(profile: str = "erased", dump_path: pathlib.Path | None = None) -> list[str]:
    cmd = [str(OPENOCD), "-s", str(OPENOCD_SCRIPTS), "-f", "interface/stlink.cfg",
           "-c", "transport select swd", "-f", "target/stm32f4x.cfg", "-c", "reset_config none", "-c", "init"]
    for _, c, _, _ in reads_for(profile):
        cmd += ["-c", c]
    if profile in DUMP_BYTES and dump_path is not None:
        cmd += ["-c", "dump_image {%s} 0x08000000 %d" % (str(dump_path).replace("\\", "/"), DUMP_BYTES[profile]())]
    return cmd + ["-c", "shutdown"]


def parse_reads(text: str, profile: str = "erased") -> dict[str, list[str]]:
    """Map read name -> list of hex words, only when the expected word count is present."""
    seen: dict[str, list[str]] = {}
    for addr, words in LINE.findall(text):
        seen.setdefault(addr.lower(), []).extend(w.lower() for w in words.split())
    out = {}
    for name, _, addr, n in reads_for(profile):
        w = seen.get(addr)
        if w is not None and len(w) == n:
            out[name] = w
    return out


def evaluate(ports: list[dict], openocd_rc: int | None, text: str, profile: str = "erased",
             dump: bytes | None = None) -> dict:
    stl = [p for p in ports if p.get("is_stlink")]
    r: dict = {"stlink_ports": [p["device"] for p in stl], "openocd_rc": openocd_rc, "checks": {}}
    c = r["checks"]
    c["P1_exactly_one_stlink_vcp"] = len(stl) == 1
    c["P2_openocd_rc_zero"] = openocd_rc == 0
    reads = parse_reads(text or "", profile)
    r["profile"] = profile
    r["reads"] = reads
    c["P3_required_reads_parsed"] = all(k in reads for k in REQUIRED)
    dev = rev = fkb = None
    if "idcode" in reads:
        v = int(reads["idcode"][0], 16)
        dev, rev = v & 0xFFF, v >> 16
        r["dev_id"], r["rev_id"] = f"0x{dev:03x}", f"0x{rev:04x}"
    if "flash_size" in reads:
        fkb = int(reads["flash_size"][0], 16)
        r["flash_kb"] = fkb
    c["P4_dev_id_0x413"] = dev == 0x413
    c["P5_flash_1024kb"] = fkb == 1024
    head = reads.get("flash_head")
    erased = lambda w: w is not None and len(w) == 4 and all(x == "ffffffff" for x in w)  # noqa: E731
    if profile == "proof-hw01":
        c["P6a_vector_sp_0x20020000"] = head is not None and head[0] == "20020000"
        rv = int(head[1], 16) if head is not None else 0
        c["P6b_reset_vector_in_proof_image"] = bool(rv & 1) and 0x08000000 <= (rv & ~1) < 0x08000000 + PROOF_IMAGE_BYTES
        c["P6c_proof_build_markers"] = dump is not None and len(dump) == PROOF_IMAGE_BYTES and \
            all(m in dump for m in PROOF_MARKERS)
        c["P6d_sector2_3_header_samples_erased"] = erased(reads.get("sector2_head")) and erased(reads.get("sector3_head"))
        r["dump_bytes"] = None if dump is None else len(dump)
        r["header_sample_note"] = "sector 2/3 checks are 16-byte samples, not blank checks"
    elif profile == "main-hw02":
        ref = MAIN_HW02_BIN.read_bytes() if MAIN_HW02_BIN.exists() else None
        c["P6a_archived_hw02_image_present"] = ref is not None and len(ref) > 0
        c["P6b_flash_equals_hw02_image"] = ref is not None and dump is not None and dump == ref
        c["P6c_sector4_5_header_samples_erased"] = erased(reads.get("sector4_head")) and erased(reads.get("sector5_head"))
        r["dump_bytes"] = None if dump is None else len(dump)
        r["header_sample_note"] = "sector 4/5 checks are 16-byte samples, not blank checks"
    elif profile == "netmute-hw03":
        ref = NETMUTE_HW03_BIN.read_bytes() if NETMUTE_HW03_BIN.exists() else None
        c["P6a_archived_hw03_image_present"] = ref is not None and len(ref) > 0
        c["P6b_flash_equals_hw03_image"] = ref is not None and dump is not None and dump == ref
        c["P6c_sector6_header_sample_erased"] = erased(reads.get("sector6_head"))
        r["dump_bytes"] = None if dump is None else len(dump)
        r["header_sample_note"] = "sector 6 check is a 16-byte sample, not a blank check"
    elif profile == "netmute-hw04":
        ref = NETMUTE_HW04_BIN.read_bytes() if NETMUTE_HW04_BIN.exists() else None
        c["P6a_archived_hw04_image_present"] = ref is not None and hashlib.sha256(ref).hexdigest() == NETMUTE_HW04_SHA256
        c["P6b_flash_equals_hw04_image"] = ref is not None and dump is not None and dump == ref
        c["P6c_sector6_header_sample_erased"] = erased(reads.get("sector6_head"))
        r["dump_bytes"] = None if dump is None else len(dump)
        r["header_sample_note"] = "sector 6 check is a 16-byte sample, not a blank check"
    elif profile == "netfeat-hw08":
        ref = NETFEAT_HW08_BIN.read_bytes() if NETFEAT_HW08_BIN.exists() else None
        c["P6a_archived_hw08_image_present"] = ref is not None and hashlib.sha256(ref).hexdigest() == NETFEAT_HW08_SHA256
        c["P6b_flash_equals_hw08_image"] = ref is not None and dump is not None and dump == ref
        c["P6c_sector6_header_sample_erased"] = erased(reads.get("sector6_head"))
        r["dump_bytes"] = None if dump is None else len(dump)
        r["header_sample_note"] = "sector 6 check is a 16-byte sample, not a blank check"
    else:
        c["P6_header_sample_erased"] = erased(head)
        r["header_sample_note"] = "16-byte sample at 0x08000000 only; not a blank check of sectors 0-5"
    r["pass"] = all(v is True for v in c.values())
    return r


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--expect", choices=["erased", "proof-hw01", "main-hw02", "netmute-hw03", "netmute-hw04",
                                         "netfeat-hw08"], default="erased")
    profile = ap.parse_args(argv).expect
    if PREFLIGHT.exists():
        PREFLIGHT.unlink()                     # a stale PASS must never authorise an upload
    out = evidence_dir("probe")
    ports = list_stlink_ports()
    write_json(out / "ports.json", ports)
    stl = [p for p in ports if p["is_stlink"]]
    rc, text, dump = None, "", None
    dump_path = out / f"flash_0x08000000_{DUMP_BYTES[profile]() if profile in DUMP_BYTES else 0}.bin"
    if len(stl) == 1:                          # do not touch the debugger unless P1 holds
        cmd = openocd_cmd(profile, dump_path)
        try:
            proc = run(cmd, timeout=60)
            rc, text = proc.returncode, proc.stdout + proc.stderr
        except Exception as e:  # noqa: BLE001 - timeout / missing tool -> STOP
            text = f"openocd failed to run: {e}"
        (out / "openocd.log").write_text(redact(" ".join(cmd) + "\n\n" + text), encoding="utf-8")
        if profile in DUMP_BYTES and dump_path.exists():
            dump = dump_path.read_bytes()
    r = evaluate(ports, rc, text, profile, dump)
    r["utc"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    r["evidence_dir"] = out.name
    write_json(out / "result.json", r)
    for k, v in r["checks"].items():
        print(f"{k}: {'PASS' if v else 'STOP'}")
    print(f"profile={profile} dev_id={r.get('dev_id')} rev={r.get('rev_id')} flash_kb={r.get('flash_kb')} "
          f"header={r['reads'].get('flash_head')} -> {'PASS' if r['pass'] else 'STOP'}")
    if r["pass"]:
        write_json(PREFLIGHT, {"utc": r["utc"], "evidence_dir": out.name, "uid": r["reads"]["uid"],
                               "dev_id": r["dev_id"], "rev_id": r["rev_id"], "profile": profile})
    else:
        print("STOP: preflight failed - do not upload; report to the user.")
    print(f"evidence: {redact(str(out))}")
    return 0 if r["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
