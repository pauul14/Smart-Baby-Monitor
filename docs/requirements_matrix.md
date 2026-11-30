# Requirements and evidence matrix

Source: `BCA182 - Project 1.pdf` (8 pages; page numbers are the PDF's own "Page | n" footers). Reconciled
2026-11-21 with hardware sessions HW-01…HW-09 and ML candidates C2–C5 (`evidence/hardware/`, `docs/ml.md`). Status: **DONE** (verified, evidence linked),
**PARTIAL** (part verified; the open part is named), **OFFLINE** (implemented and tested without hardware),
**PENDING** (not done / waiting), **BLOCKED** (needs a user/instructor decision). No item is DONE without real evidence.

Session folders: HW-01 `proof_20261118T1228Z`, HW-02 `hw02_20261118T1333Z`, HW-03 `hw03_20261119T0805Z`,
HW-04 `hw04_20261119T1335Z`, HW-05 `hw05_20261119T1426Z`, HW-06 `hw06_20261119T1559Z`, HW-07 `hw07_20261119T1713Z`,
HW-08 `hw08_20261120T0708Z`, HW-09 `hw09_20261121T0356Z` (all under `evidence/hardware/`).
**Installed image now:** diagnostic capture image `netfeat_c3` ELF `c0518509…` (since HW-08; HW-09 probe byte-for-byte),
not the product-test image `netmute` `63b2be03…`; a demo of product behaviour needs an approved re-upload.

| ID | Requirement (PDF page) | Status | Evidence / location |
|---|---|---|---|
| R1 | RT-Spark STM32F407; no RT-Thread OS/Studio/Arduino/ESP-IDF in final firmware (p.1–2) | DONE | `platformio.ini` (`framework = stm32cube`); images run on the board HW-01…HW-06 |
| R2 | VS Code + PlatformIO, ST STM32, `framework = stm32cube`, FreeRTOS middleware (p.2) | DONE | `platformio.ini`, `lib/FreeRTOS-Kernel`, `include/FreeRTOSConfig.h`; HW-02 6 tasks running |
| R3 | Verified board manifest matching MCU, clock, flash, RAM, upload, linker (p.2) | DONE | `boards/rt_spark_f407zg.json`; HW-01 identity dev 0x413, 1024 KB, upload Verified OK |
| R4 | Clean build, flashing, serial log, LED blink, ≥1 FreeRTOS task before the full project (p.2) | DONE | HW-01: 0 warnings, Verified OK, 3 tasks 500 ms ± 1 µs; LED colour naming resolved (F2, `docs/hardware/indicator_identification.md`) |
| R5 | Git/GitHub from the beginning; exclude `.pio` and secrets; branches/commits/tag (p.2, p.7) | PENDING (Codex; no Git publication by Claude) | `.gitignore`, `docs/git_handoff.md` |
| R6 | Inventory of onboard resources; justify exclusions and any external module (p.3) | DONE (document) | `docs/hardware/inventory.md` |
| R7 | Temperature & humidity with documented thresholds (p.3) | DONE | HW-03 E fingertip +2.15 °C / +4.6 % RH; rh_high alarm (85 %/60 s, off < 82 %) raised by the room in HW-02/05/06 |
| R8 | AP3216C light + proximity only for obstruction/placement (p.3) | DONE: proximity/obstruction (HW-03 E); light change 0 → 609–928 → 0 lux with light_change events (HW-07 T2) | HW-03 markers/serial |
| R9 | ICM20608 movement/orientation of the DEVICE only (p.3) | DONE | HW-02 WHO_AM_I 0xAF; HW-03 E tilt 62.6° → `device_moved` |
| R10 | Wi-Fi + display: send readings/events; local status (p.3) | DONE | HTTPS uploads HW-03…HW-06; LCD 3 pages (HW-03 photos), dark palette (HW-05 `D_photo_page1.png`) |
| R11 | LEDs/buzzer/buttons: states, acknowledge/mute/test (p.3) | PARTIAL: buzzer test + DOWN stop (HW-03 E), LEDs, single key registration (HW-05 D), test alarm + ack (HW-03 G, HW-05 F, HW-06 H) DONE; test-alarm expiry (F5) verified on the device `#ALM` trace (HW-08 D, diagnostic image; not observed on LCD/phone, not on the product image) | HW-03, HW-05; F5: HW-08 `SESSION.md` step D |
| R12 | Timestamp + retain events across network interruptions (RTC/flash/TF) (p.3) | PARTIAL: retention across network outages DONE (HW-05 F R6, HW-06 H R6, `evq_drop_e=0`); storage is RAM only — 64 queued items lost at power-off (HW-03 J), no flash/TF retention | `bm_evq_*`; session reports |
| R13 | External microphone; documented rate/duration/format; buffering/noise (p.1–2, p.4) | **BLOCKED** (instructor acceptance of onboard M1). Onboard path documented and capture verified (HW-05 R; distance unverified) | `docs/audio_microphone_decision.md`, `docs/ml.md` |
| R14 | Cry vs non-cry classifier, cited sources, separate train/val/test, source/licence/balance/counts (p.4) | DONE (offline): FROZEN cry-a021629081, validation-only selection, offline test once (F1 0.89 clean / 0.85 device-like) | `docs/ml.md`, `ml/models/frozen.json`, `ml/reports/test_report_offline.json` |
| R15 | Confidence threshold + event confirmation rule (p.4) | DONE (PROVISIONAL): on-device 2-of-3 rule agrees with device cry events in 61/61 HW-07 trials; host tests | `bm_cry_update` k-of-n + suppression, `tests/host/` |
| R16 | On-device lightweight model; quantify RAM/timing/throughput/latency/privacy (p.4) | PARTIAL: on device; RAM from ELF; timing measured (4.23 ms per 1.024 s window, 0 overruns, HW-06); device cry event → phone 2.6–5.5 s (HW-07, provisional); sound → event not measured | `docs/ml.md`, HW-06 `checks.json` |
| R17 | No continuous identifiable audio stored/streamed; deletion defined (p.4) | OFFLINE (design + code: telemetry carries events/readings only) | `src/core/json.c`, `docs/architecture.md` |
| R18 | Tasks for sensing, audio, connectivity, display/alarm, logging; queues/semaphores/mutexes (p.4) | DONE | HW-02 13 min; HW-06 22 min, 0 queue drops |
| R19 | Non-blocking acquisition, priorities, ISR-to-task coordination (p.4) | DONE | HW-02 49,225 / HW-06 83,175 DMA halves, 0 overruns |
| R20 | Heap, stack HWM, task periods, worst latency (p.4–5) | DONE | HW-02 (offline image) and HW-06 (network load): heap min 18,968 B, stack min 86 words, sensor period max 104.4 ms |
| R21 | Sensor/Wi-Fi/storage fault handling; Wi-Fi loss queueing; reconnection; fault state (p.4–5) | PARTIAL: Wi-Fi/backend loss queueing + reconnection DONE (HW-05 F, HW-06 H; F1, F6 fixed); fault reporting path verified OFFLINE (backend contract test: state "fault" → status + high-priority alert → resolved); detection of a real sensor/audio failure on the board NOT verified (no fault induced); F7 (app crying tile ignored state-only audio faults) fixed in the backend 2026-11-20, offline-tested | session reports; `tests/host/` |
| R22 | Backend: authenticated ingestion + transport protection (p.5) | DONE | board TLS uploads HW-03…06 (hs_fail 0); `evidence/offline/backend_tls_selftest.json` (negative cases) |
| R23 | Inference endpoint when not on device (p.5) | N/A (on-device inference) | D4 |
| R24 | DB with readings, events, status, acknowledgements (timestamped) (p.5) | DONE | `backend/app/db.py`; HW-05/06 R6 queries on real data |
| R25 | Mobile API for recent/history (p.5) | DONE | `/api/v1/status, readings, events, alerts, settings`; phone requests in HW-03…06 backend logs |
| R26 | Notifications with debouncing (p.5) | PARTIAL: debouncing OFFLINE (backend tests); notification delivered on the phone (HW-03 G, button-triggered) | `backend/app/alerts.py`, `smoke_20261119T0805Zg` |
| R27 | RW007 via HAL-compatible interface; verify TCP/TLS before HTTPS (p.5) | DONE | `docs/rw007_protocol.md`, `docs/tls_selection.md`; on-board HTTPS HW-03…06 |
| R28 | No credentials in Git (p.5) | OFFLINE | `.gitignore`, `tools/provision.py` writes only ignored files |
| R29 | Android: live values, cry state, device/network condition (p.5) | DONE (live values, online, sound "Listening", alerts; HW-03 D); cry state shown only with synthetic data until E2 | HW-03 marker `D_app_observed`; `evidence/phone/` |
| R30 | Android: labelled notification for cry (p.5) | DONE (PROVISIONAL audio source): "Possible baby crying detected" notifications delivered 6/6 for device cry events (HW-07 T4); test-alarm notification (HW-03 G) | `smoke_20261119T0805Zg` |
| R31 | Android: history (p.5) | DONE (real-backend events/readings on the phone) | `evidence/phone/ui_apk_63022c78/` |
| R32 | Android: last update time + stale distinction (p.5) | PARTIAL: last-update shown; stale indication on the phone not yet recorded during an outage | `docs/ui_design.md`; PENDING demo/outage record |
| R33 | Android: acknowledge + view alert settings (p.5) | DONE | HW-03 G `#ACK,remote`; real-backend `/settings` on the phone (`ui_apk_63022c78`) |
| R34 | Android: API/connectivity errors without freezing (p.5) | OFFLINE (JVM tests); not recorded on the phone | `evidence/offline/android/` |
| R35 | Not presented as medical/safety device (p.5–6) | DONE | disclaimer in API status, app, README, report |
| E1 | ≥20 unseen cry + ≥20 non-cry clips; confusion matrix, P/R/F1 (p.5) | PARTIAL: offline test once; on-device **PROVISIONAL** HW-07 (onboard mic): TP 6 / FN 18 / FP 0 / TN 37, recall 0.25; external-mic compliance **BLOCKED** (instructor) | `ml/reports/test_report_offline.json`; `docs/hardware/remaining_tests.md` |
| E2 | ≥10 triggered-event trials, capture-to-notification time, delivery (p.5) | PARTIAL (PROVISIONAL, HW-07): 24 cry trials, 6 detected, 6/6 delivered; event → phone 2.6–5.5 s, playback → phone 6.0–10.3 s; capture → notification not measured | `tools/hw/evaluate_acoustic.py`; HW-03 erratum |
| E3 | Live timestamped T/RH, light, proximity, motion with controlled changes (p.5) | DONE: T/RH, proximity, motion (HW-03 E); light (HW-07 T2) | HW-03 |
| E4 | Concurrent tasks, sampling periods, heap, stack margins (p.6) | DONE | HW-02 `hw02_check.json`, HW-06 `checks.json` |
| E5 | Wi-Fi disconnect/restore, local alerts, post-recovery events (p.6) | DONE | HW-05 `resilience_backend_20261119T1426Zb` (R1–R6), HW-06 `resilience_wifi_20261119T1559Zw` (R1–R7); observation O1 |
| E6 | History, stale indication, ack, reset/restart, normal/alert/fault (p.6) | PARTIAL: history, ack, restart (HW-03 J), normal + alert states DONE; fault state OFFLINE only (see R21); stale: server-side stale/offline timeline HW-07; phone recording held by the user | see R31–R33; HW-03 J |
| E7 | Reference instrument comparison where available (p.6) | UNAVAILABLE (no instrument; recorded HW-07) | — |
| S1 | Classroom fixture, licensed prerecorded audio, never an infant (p.6) | POLICY (followed in all sessions) | README, report §10 |
| D-1 | Repo with PlatformIO project, backend, app, README, wiring, versions, build/flash, tagged version (p.7) | PARTIAL: content complete locally; Git/tag PENDING (Codex) | `docs/git_handoff.md` |
| D-2 | Report: objective, architecture, inventory, external-module justification, wiring, task design, data flow (p.7) | PARTIAL: draft complete and reconciled to HW-10/C4; student fields MISSING; E1/E2 remain PROVISIONAL (onboard mic, instructor decision) | `docs/report/project_report.md` |
| D-3 | ML documentation (p.7) | DONE (on-device PROVISIONAL HW-07 recorded as USED; board-domain captures HW-08/HW-09; candidates C2–C5 documented; C3D passed its original screen but was withheld after room-noise diagnostics, the other candidates failed, none exported; improved on-device performance NOT achieved) | `docs/ml.md`, `ml/c2/BENCHMARK.md` |
| D-4 | Test results: unit tests, static analysis, logs, latency, classification, memory/stack, fault recovery (p.7) | PARTIAL: offline ALL PASS + hardware logs; classification/latency on device PENDING | `evidence/offline/`, `evidence/hardware/` |
| D-5 | Demo video (p.7) | PENDING (script ready) | `docs/report/demo_video_script.md` |

## Discrepancies recorded
1. PDF names **AHT10**; the board's sensor follows the AHT2x protocol (photo AHT20, driver AHT21, CRC verified).
2. PDF requires an **external microphone**; the board has onboard **M1** on the ES8388 → instructor decision (R13).
3. Schematic lists **W25Q128 (16 MB)**; Lab 4 read JEDEC EF4017 = **W25Q64 (8 MB)**.
4. Schematic net **GPIO_LED_B** (PF11) drives a **yellow** LED on this board (F2).
