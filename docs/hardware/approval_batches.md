# Hardware approval batches

No hardware action runs without the user's explicit approval of the exact batch
below. An approval covers only the listed steps, in order, once. Anything else
(an extra upload, reset, erase, debugger write, persistent storage write,
or peripheral test with effects) needs a new batch.

Recorded baseline before this project (from the user's message, 2026-11-18):
internal flash sectors 0–5 (0x08000000–0x0803FFFF) erased and verified,
BKP0R–BKP7R cleared; other sectors, other backup registers, option bytes and
external flash preserved; MCU left halted; user told to power off.
Serial port COM3 is historical only — ports are enumerated fresh each session.
State observed by Claude on 2026-11-18 18:3x local time (read-only): no ST-LINK
USB device present; only Bluetooth serial ports COM4–COM7 → board disconnected
or powered off.

---

## HW-01 — Board proof (read-only identity probe + one upload + serial capture)

### Execution log
- **Rev 2, approved by the user and run 2026-11-18 12:19:57 UTC — STOPPED at step B.**
  P1 PASS (exactly one ST-LINK VCP: COM3, 0483:374B). P2 STOP: OpenOCD exited 1 with
  "Debug adapter doesn't support 'hla_swd' transport". The probe command forced
  `transport select hla_swd`; tool-openocd 0.12 binds `interface/stlink.cfg` to the
  `st-link` driver, which offers `swd`/`dapdirect`. OpenOCD failed while parsing its
  configuration, **before `init`**: the adapter was not opened and the target was not
  accessed (no DBGMCU writes). No build/capture/upload was started. Evidence:
  `evidence/hardware/probe_20261118T121957Z/`. No retry (not approved).
- Offline fix: probe now uses `transport select swd`, identical to PlatformIO's upload
  arguments (platform.py); regression test added (29 tool tests pass). A re-run needs
  a new approval (rev 3 = rev 2 with this one-line transport change).
- **Rev 3, approved and run 2026-11-18 12:28–12:30 UTC.**
  B PASS (COM3; OpenOCD rc 0; dev 0x413 rev 0x101F; 1024 KB; UID 00300042 34335115
  39303938; 16-byte header sample FFFFFFFF x4). C build SUCCESS, 0 warnings, ELF SHA-256
  d652881ef000714d1d2b4d705611d29ac3655b191ad0be0c64c99d27acf78c1a. E one upload: guard
  allowed (HW-01/proof), "Programming Finished", "Verified OK", "Resetting Target", rc 0.
  The OpenOCD log (level -d1) does not list erased sectors; sectors 0-1 are inferred from
  `program` erasing only the image span 0x08000000-0x080048E7. F: boot `reset=software`,
  HSE ok, SYSCLK 168 MHz, 10 reports over 50 s, blink period 499,999-500,001 us, lateness
  0 us with the load task running (1000 bursts), stack HWM blink/report/load = 221/334/229
  words, heap_free 42,552 B, no #FATAL. **P6 not established**: every #PROOF line was cut
  at the 200-byte console buffer, so heap_min was never logged (P8 truncation also fails).
  Fixed offline (384-byte line buffer, checker P8); confirming heap_min needs a new
  approval. Evidence: `evidence/hardware/probe_20261118T122804Z/`,
  `evidence/hardware/upload_20261118T122905Z.json`, `evidence/hardware/proof_20261118T1228Z/`.
  **G (operator, verbatim): "yellow blinking, blue PWR steady, red steady."** The expected
  "blue D4 blinking, red off" is NOT confirmed. No firmware fault or pin remap is inferred
  from colour; identification is open (`docs/hardware/indicator_identification.md`).
- Board state after rev 3: proof firmware installed in sectors 0-1 (verified by OpenOCD);
  user instructed to switch OFF and unplug after tools stopped (current power state to be
  confirmed by the user before HW-02). The proof upload is NOT repeated to recover heap_min;
  complete memory/timing evidence is collected in HW-02.

**Status: rev 3 EXECUTED 2026-11-18 — upload verified; log checks 6/7 original pass (heap_min not logged: truncation; fixed offline); LED observation does not match the expected description (open item).
Nothing has been executed.** Latest read-only observation (2026-11-18 ~20:10
local): no ST-LINK present (Bluetooth COM4–COM7 only).

**Purpose.** Mandatory pre-integration proof (PDF p. 2): clean PlatformIO build,
flashing, serial logging, onboard LED blink, correctly scheduled FreeRTOS tasks.

**Firmware.** `env:proof` (`src/proof/` + `src/bsp/` + `src/common/`). Load image
0x08000000–0x080048E7 (18,664 B) → **internal flash sectors 0 and 1 only**
(erase span 0x08000000–0x08007FFF, 32 KiB), inside the recorded erased region.
The boot banner embeds the build time, so the ELF hash differs per build; the
hash of the exact uploaded ELF is recorded automatically by the upload guard.
Runtime effects of the proof firmware: GPIO PF11/PF12 (LEDs), USART1 PA9/PA10,
TIM2, TIM6, DWT. No flash, backup-register, RTC, option-byte or external-flash
writes; no watchdog; on a fault it halts with the red LED (no self-reset).

### Fail-closed preflight (step B) — any STOP prevents the upload
`tools/hw/probe_readonly.py` passes only if **all** hold:
P1 exactly one ST-LINK VCP (USB 0483:374B) — OpenOCD is not started otherwise;
P2 OpenOCD exit code 0; P3 all required reads parsed (DBGMCU_IDCODE, flash-size
half-word, 3-word UID, exactly 4 header words); P4 device ID 0x413; P5 flash
1024 KB; P6 the **16-byte header sample** at 0x08000000 reads FFFFFFFF ×4.
P6 is a sample consistent with the erase baseline — it is **not** a verification
that sectors 0–5 are still blank. Option bytes are read and recorded (informational).
On PASS it writes `evidence/hardware/preflight_latest.json`; on STOP it deletes it.
`tools/build/upload_guard.py` refuses `pio run -t upload` unless
`BM_APPROVED_BATCH=HW-01`, the environment is `proof`, and a non-synthetic PASS
preflight is ≤ 20 min old. (Tests: 20 mocked-output probe cases + 3 guard cases, all passing; an
end-to-end no-hardware check showed refusals stop before any upload command.)

### Writes included in this approval scope
| step | write | persistence |
|---|---|---|
| B (probe) | stock `target/stm32f4x.cfg` examine-end handler: `DBGMCU_CR |= 0x7` (debug in SLEEP/STOP/STANDBY), `DBGMCU_APB1_FZ |= 0x1800` (freeze IWDG/WWDG when halted) | temporary: cleared by power-on reset |
| E (upload) | the same DBGMCU writes; `reset init` handler writes RCC_PLLCFGR, FLASH_ACR, RCC_CR, RCC_CFGR (64 MHz HSI PLL while programming) | temporary: register state, reset afterwards |
| E (upload) | **erase + program internal flash sectors 0–1**; verify | persistent until the next approved upload |
| E (upload) | resets: `reset init` (reset + halt) and final `reset` (run) | — |

### User steps first (physical)
1. Bare board on a dry, non-conductive surface; nothing on the headers; power switch **OFF**.
2. Lower USB-C socket (ST-LINK) → laptop, data-capable cable.
3. Power switch **ON** (the MCU cannot boot from the erased sector 0; expected).
4. Tell Claude "connected".

### Claude steps after approval (stop at the first failure)
| step | command (project root) | expected | stop condition |
|---|---|---|---|
| A | port listing (inside B) | one ST-LINK VCP | 0 or ≥ 2 ST-LINK ports |
| B | `.venv\Scripts\python tools\hw\probe_readonly.py` | P1–P6 PASS | any STOP → report; **no upload** |
| C | `pio run -e proof` | SUCCESS, 0 warnings | build failure |
| D | 2nd terminal: `.venv\Scripts\python tools\hw\serial_capture.py --auto --seconds 75 --out evidence\hardware\proof_<UTC>\serial.log` | capture running | port cannot open |
| E | `$env:BM_APPROVED_BATCH="HW-01"; pio run -e proof -t upload` | guard "allowed", OpenOCD "Verified OK", reset | guard refusal or any erase/program/verify error → stop, no retry |
| F | `.venv\Scripts\python tools\hw\check_proof_log.py <serial.log> --json <dir>\proof_check.json` | P1–P7 PASS (≥ 10 reports, period 500 ms ± 2 ms, stack/heap margins, no `#FATAL`) | `#FATAL`, red LED, no output within 10 s |
| G | ask: "Is the blue LED (D4) blinking about once per second and the red LED off?" | yes | no |

### Bounds, recovery, disconnect
Exactly one upload; only the resets inherent to it; no other erase, option-byte,
backup-register or external-flash action; ≤ 10 minutes. A failed step ends the
batch; any retry is a new approval. The proof image may remain on the board.
Abnormal heat/smell/USB drop-outs: switch OFF, unplug. Disconnect only after
Claude confirms OpenOCD and the serial capture have exited (the proof firmware
never writes storage): switch OFF, then unplug.

### Evidence
`evidence/hardware/probe_<UTC>/` (ports.json, redacted openocd.log, result.json),
`evidence/hardware/upload_<UTC>.json` (guard decision + uploaded ELF SHA-256),
`evidence/hardware/proof_<UTC>/` (serial.log, proof_check.json, operator answer).

---

## HW-02 — Main firmware on hardware: sensors, LCD, LEDs, keys, buzzer, microphone path, memory/timing

**Status: EXECUTED 2026-11-18 13:32–13:46 UTC (approved by the user).**

### Execution log
- Board state at start (evidence, not assumption): ST-LINK enumerated on COM3 and the proof
  firmware reported uptime 3,795 s → powered continuously since the HW-01 upload; user photo
  confirmed power/ST-LINK cable. Sensor locations shown from the hash-verified vendor layout
  (`docs/hardware/hw02_operator_sheet.md`).
- B preflight `proof-hw01` 13:32:10 UTC: 9/9 PASS (vectors 0x20020000/0x0800433D, HW-01 build
  markers in the read-only dump, sector 2/3 samples erased) — `evidence/hardware/probe_20261118T133210Z/`.
- C build: `env:main`, 0 warnings, 60,860 B, end 0x0800EDBB → sectors 0–3.
- D capture 13:32:3x–13:46:17 UTC (840 s; host-side read-only setting, within the 15-min bound).
- E ONE upload 13:32:59 UTC: guard allowed (HW-02/main, ELF 04251d5d…), "Verified OK",
  "Resetting Target"; image archived (local only) — `evidence/hardware/upload_20261118T133259Z.json`.
- G automated checks on the saved log (`hw02_20261118T1333Z/hw02_check.json`): 17/17 PASS after the
  checker was corrected to ignore pre-upload proof-firmware lines (first, mis-scoped evaluation kept
  as `hw02_check_v1_misscoped.json`: its only failure was 8 truncated `#PROOF` lines of the old image).
- Measurements: audio 49,225 DMA halves, 0 overruns, 0 DMA errors, window 1,024 ms (775 windows),
  4,115/4,130 µs per window (median/max), audio task 25 % CPU, idle 70 %; heap_free = heap_min =
  31,112 B; stack HWM words audio 86, sensor 248, ui 268, monitor 328, net 502, health 267, timer 221,
  idle 149; sensor period max 104,063 µs, lateness max 3,172 µs; UI period max 53,376 µs
  (LCD redraw 26.2 ms); I2C errors 0. Room: 29.8–30.0 °C, 87.4–88.3 % RH (rh_high alarm started
  at 63 s, as designed; ENV beep every 5 s), light 0.7–3.5 lx, proximity 0–12 counts, tilt ≤ 0.6°.
  Retention queue full (64) with 94 oldest readings dropped and 0 events dropped (no transport in
  this image — designed offline behaviour).
- **Operator steps F1–F9 NOT performed** (no `#KEY` lines, no sensor/tilt changes in the log) and
  no operator observations were received: LED-phase identification, buzzer test/ack, LCD pages,
  controlled T/RH/light/proximity/tilt changes and the M1 check remain **UNCONFIRMED**.
- All tools stopped at 13:4x; user instructed to switch OFF and unplug.

**Board state assumed at start:** HW-01 proof firmware in sectors 0–1 (Verified OK
2026-11-18 12:29 UTC); sectors 2–5 last known erased (baseline; only 16-byte samples
checked). Confirm the board is OFF/unplugged before starting.

**Image.** `env:main` (logger 384 B, LED identification phase, model `cry-46d8323100`
— development, not frozen). Current build: load 0x08000000–0x0800EDBB (60,860 B),
(the ELF hash changes on every rebuild because the boot banner embeds the build time; the
guard records and archives the exact uploaded ELF) →
**internal sectors 0–3, erase span 0x08000000–0x0800FFFF (64 KiB)**: replaces the proof
image in 0–1 and programs 2–3. Any rebuild is re-mapped before step E; growth past
0x08010000 would add sector 4 and stops the batch for re-approval.

### Fail-closed preflight — recognises the installed proof firmware
`.venv\Scripts\python tools\hw\probe_readonly.py --expect proof-hw01` (pyserial from
PlatformIO's Python): P1 exactly one ST-LINK VCP; P2 OpenOCD rc 0; P3 required reads;
P4 dev 0x413; P5 1024 KB; **P6a** SP word 0x20020000; **P6b** Thumb reset vector inside
0x08000000–0x080048E7; **P6c** read-only `dump_image` of 0x08000000 + 18,664 B (host
file) contains "bm-proof", "0.1.0", "Nov 18 2026", "20:11:03" (the HW-01 serial banner);
**P6d** 16-byte samples at 0x08008000 and 0x0800C000 read FFFFFFFF ×4 (samples, not
blank checks). Any STOP → no upload. The upload guard requires `BM_APPROVED_BATCH=HW-02`,
env `main`, a `proof-hw01` PASS ≤ 20 min old, and archives the uploaded ELF/BIN.
(Tests: 39 tool tests pass, incl. 6 for this profile.)

### Writes and effects included in this approval scope
| step | effect | persistence |
|---|---|---|
| B | OpenOCD examine-end: DBGMCU_CR \|= 0x7, DBGMCU_APB1_FZ \|= 0x1800 | temporary (power-on reset) |
| E | same DBGMCU writes; `reset init` clock writes (RCC_PLLCFGR, FLASH_ACR, RCC_CR, RCC_CFGR) | temporary |
| E | **erase + program internal sectors 0–3**, verify | persistent until next approved upload |
| E | two resets (`reset init`, final `reset`) | — |
| run | sensor configuration over I2C (ICM-20608 U5 reset/config, AP3216C U7 reset/mode, AHT21 U8 init command only if its calibration bit is clear), ES8388 U11 register writes with read-back, I2S3 + DMA (PA15/PB3/PB4 leave JTAG function; SWD unaffected), RNG, FSMC LCD, LEDs, PG8 RS485 DE held low (receive) | volatile (lost at power-off) |
| run | **buzzer may sound**: test alarm (UP key), and if an alarm condition starts (e.g. humidity ≥ 85 % for 60 s, a cry decision by the development model). DOWN acknowledges | — |
Not done: no internal-flash write by firmware, no backup-register/RTC/option-byte write,
no W25Q64 access, RW007 untouched (not in this image), no watchdog.

### Steps (stop at the first failure; no retry)
| step | action | expected | stop |
|---|---|---|---|
| A/B | preflight `--expect proof-hw01` | P1–P6d PASS | any STOP |
| C | `pio run -e main`; sector map | SUCCESS, 0 warnings, sectors 0–3 | build failure / sector 4 |
| D | serial capture 420 s (`serial_capture.py --auto --seconds 420`) | running | port error |
| E | `BM_APPROVED_BATCH=HW-02 pio run -e main -t upload` | guard allowed, Verified OK | refusal/error |
| F | operator cues (Claude announces each, times logged): (1) watch LCD "LED TEST 1/3, 2/3, 3/3" (4 s each) and say which LED/colour/silkscreen label lights in each phase; (2) 60 s quiet; (3) speak/clap 30–50 cm from the board 15 s; (4) fingertip on U8 (AHT21) 60 s; (5) cover U7 (AP3216C) 10 s, then shade it 10 s; (6) tilt the board > 30° for 10 s, put it back; (7) UP (test alarm), then DOWN (ack); (8) LEFT/RIGHT pages; (9) look for the round microphone capsule M1 near U11/the audio jack and say whether it is fitted | — | `#FATAL`, heat/smell, buzzer won't stop (power off) |
| G | `tools\hw\check_main_log.py <log> --json …` | boot, sensor IDs, LCD 0x81B3, codec read-back, I2S, 3 LED phases, windows ≈ 1.024 s, ≥ 95 % valid windows, no audio overruns after start, heap_min > 4 KB, stack HWM > 48 words, no truncation, no `#FATAL` | report failures; no retry |

Evidence: probe dir (incl. dump), `upload_<UTC>.json`, archived image, serial log,
check JSON, operator answers with times. Records heap_min, stack HWM per task, task
periods/lateness, audio processing time per window, audio overruns (memory/timing
evidence E4, partial E3).

Bounds: one upload, its two resets, ≤ 15 min. Disconnect only after Claude confirms
OpenOCD and capture have exited: switch OFF, unplug. Recovery: power off; a later
approved upload can restore the proof or a corrected image.


---

## HW-03 — see `docs/hardware/hw03_morning_batch.md` (revision 4; rev 3 in `hw03_package.md` superseded)

Revision 3 (2026-11-18) is the single reviewable package: provisioned image pinned by hash, upload scope, firewall options, operator sequence, training capture, stop conditions, recovery. Revisions 1 and 2 were never executed and are superseded.

---

## HW-04 — Frozen image: independent evaluation, formal notification trials, controls, restart, video (DRAFT)

Only after HW-03 capture → retrain → validation → export/parity → **freeze** (`ml/freeze.py`, recorded
before any test clip is listed). Image `env:net` built from the frozen tree (no feature dump), mapped
from its ELF (expected sectors 0–5). Preflight compares the board with the archived HW-03 image.
Sequence: E1+E2 `tools/hw/evaluate_acoustic.py` (≥ 20 unseen cry + ≥ 20 non-cry incl. speech, music,
household noise, silence; every cry trial followed to backend alert and phone receipt; detection and
delivery failures counted separately; ≥ 10 cry trials) → controls/stale/ack demonstration →
ONE user power cycle for restart semantics (boot event, new boot_id, queue loss documented) →
video recording of selected steps. Limits: 1 upload + 2 inherent resets + 1 power cycle.
No result from this batch is used for tuning; if tuning were ever needed, new independent clips
would be required.
