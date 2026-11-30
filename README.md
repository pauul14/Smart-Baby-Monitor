# Smart Baby Monitoring System — BCA182 Project 1

IoT baby-monitor **classroom prototype** on the RT-Thread RT-Spark (Spark-1,
STM32F407ZGT6) with STM32Cube HAL + FreeRTOS firmware built in VS Code/PlatformIO,
an on-device cry/non-cry classifier, a local HTTPS backend (FastAPI + SQLite) and
an Android app.

> **Not a medical or safety device.** It cannot replace direct adult supervision
> or a certified infant monitor. Tests use a classroom fixture and licensed
> prerecorded audio only — never an infant. Proximity is used only for
> obstruction/placement, the IMU only for movement of the monitor itself.

Student fields (PDF p. 1): Last name **[MISSING]**, First name **[MISSING]**,
Date **[MISSING]**, Subject/Section **[MISSING]**.

## Current cry-detection handoff (2026-11-30)

C9 passed its initial offline screen and failed verification on bandwidth, false alerts, and RAM. See the [C9 handoff](ml/c9/HANDOFF.md) for the results and remaining work. The HW-07 on-board result remains provisional.

The repository includes selected session summaries. Raw captures, user photos, and diagnostic images are kept with the local lab evidence.

## Status (2026-11-21) — evidence-backed only

| part | state | evidence |
|---|---|---|
| Board proof `env:proof` | HW-01: upload verified, 3 tasks, 500 ms ± 1 µs | `evidence/hardware/proof_20261118T1228Z/` |
| Main firmware (6 FreeRTOS tasks, sensors, LCD, keys, buzzer, ES8388/I2S audio, on-device model) | HW-02: 17/17 checks; HW-06 under network load: 0 audio overruns in 83,175 DMA halves, heap min 18,968 B, 4.23 ms per audio window | `evidence/hardware/hw02_20261118T1333Z/`, `hw06_20261119T1559Z/` |
| Network firmware (RW007 + lwIP 2.2.1 + Mbed TLS 3.6.8, HTTPS) | runs on the board since HW-03; backend outage (HW-05) and router Wi-Fi outage (HW-06) recovered without event loss | `evidence/hardware/resilience_*` |
| Installed image | **diagnostic capture image `env:netfeat_c3` ELF `c0518509…`** (since HW-08; HW-09 probe byte-for-byte): netmute configuration + feature dump + BMFEAT2 extractor + `#ALM` trace, baseline weights; not a product image. Product-test image `env:netmute` `63b2be03…` (HW-04) is archived; restoring it needs an approved upload | `evidence/hardware/prepared_HW-08.json`, `hw09_20261121T0356Z/` |
| Findings F1–F6 from HW-03 | F1, F3, F6 verified fixed on hardware; F2 naming resolved; F4 microphone response verified; F5 verified on the device `#ALM` trace (HW-08 D, diagnostic image; not observed on LCD/phone) | `docs/report/project_report.md` §6 |
| Backend (`backend/`) | tests + TLS checks pass; real data from the board and the phone | `evidence/offline/` |
| Android app (`android/`) | APK `63022c78…` on the Realme 5: live values, history, settings, acknowledge, test notification | `evidence/phone/`, HW-03 |
| Cry classifier (`ml/`) | frozen `cry-a021629081`; offline test once (F1 0.89 clean / 0.85 device-like); **on-device evaluation pending** | `docs/ml.md` |
| Microphone | onboard M1 fitted and responding (HW-05); **instructor acceptance pending** | `docs/audio_microphone_decision.md` |
| PROVISIONAL on-device cry evaluation (HW-07, onboard mic) | recall 0.25, precision 1.00 (24 cry / 37 non-cry); 6/6 detected cries delivered to the phone; not external-microphone evidence | `evidence/hardware/hw07_20261119T1713Z/` |
| Cry-detection improvement | diagnosis done; board-domain captures HW-08/HW-09; candidates C2–C5 documented: C3D passed its original screening criteria but was withheld after room-noise diagnostics; the other candidates failed their criteria; none exported (on-device result stays HW-07 PROVISIONAL) | `docs/ml.md`, `ml/c2/BENCHMARK.md` |
| Still open | instructor microphone decision; student fields; demo video (needs an approved re-upload of the HW-04 image to show product behaviour); phone stale recording into evidence; Acknowledge-all APK install (Codex); Git/tag (Codex) | `docs/report/project_report.md` §9 |

Full requirement-by-requirement status: [docs/requirements_matrix.md](docs/requirements_matrix.md).
Session continuity: [RESUME.md](RESUME.md).

## Repository layout

| path | content |
|---|---|
| `platformio.ini`, `boards/` | PlatformIO project, custom RT-Spark manifest, linker script |
| `include/` | `FreeRTOSConfig.h`, generated `stm32f4xx_hal_conf.h` |
| `lib/FreeRTOS-Kernel/` | FreeRTOS V10.3.1 (MIT), vendored unmodified from STM32CubeF4 1.28.1 |
| `src/bsp/` | pins (from schematic), clock tree, timebase, console, fault handling |
| `src/core/` | portable logic: thresholds, cry confirmation, alarms, retention queue, motion, JSON |
| `src/proof/` | mandatory board proof application |
| `src/app/`, `src/audio/`, `src/net/` | FreeRTOS tasks, audio features + model, RW007/lwIP/TLS uplink |
| `ml/` | dataset manifests, feature extraction, training, export, freeze, offline test |
| `android/` | Android app (Kotlin) |
| `backend/` | FastAPI service, SQLite store, tests |
| `tools/` | build helpers (upload guard, image pin), provisioning, offline checks, hardware-session and phone tools |
| `tests/` | host C tests, tool tests |
| `docs/` | requirements matrix, inventory/pins, architecture, protocols, rules, approval batches |
| `evidence/` | offline check outputs; hardware evidence (only real sessions) |

## Build (no hardware needed)

```powershell
$pio = "$env:USERPROFILE\.platformio\penv\Scripts\pio.exe"
& $pio run -e proof
& "$env:USERPROFILE\.platformio\penv\Scripts\python.exe" -m venv .venv
.venv\Scripts\python -m pip install -r backend\requirements.txt
.venv\Scripts\python tools\run_offline_checks.py
```

Exact versions: [docs/dependency_versions.md](docs/dependency_versions.md).

## Flash and run (hardware — approval required)

Uploading erases/programs internal flash and resets the MCU. Each hardware
action follows a written, approved batch: [docs/hardware/approval_batches.md](docs/hardware/approval_batches.md).

```powershell
$env:BM_APPROVED_BATCH = "<batch>"      # upload_guard refuses anything not in an approved, pinned batch
& $pio run -e <env> -t upload            # ST-LINK (lower USB-C), OpenOCD
& $pio device monitor -b 115200          # console on the ST-LINK virtual COM port
```

## Backend (local LAN, HTTPS only)

```powershell
.venv\Scripts\python tools\provision.py --server-ip <laptop LAN IPv4>   # private CA, tokens, ignored files
.venv\Scripts\python backend\run_server.py
```

Secrets are written only to git-ignored files (`secrets/`, `backend/config.local.toml`,
`include/bm_secrets.h`, `android/.../raw/bm_ca.pem`).

## Attribution

See [ATTRIBUTION.md](ATTRIBUTION.md). No project licence has been chosen.
