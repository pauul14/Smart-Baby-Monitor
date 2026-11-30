# BCA182 Project 1 — Smart Baby Monitoring System (report draft)

Status: DRAFT 2026-11-21, reconciled with hardware sessions HW-01…HW-09 and ML candidates C2–C5. Every number below comes from a saved
evidence file. Items marked **[PENDING]** have no evidence yet and must not be presented as results.

Student: **[MISSING: last name, first name, date, subject/section]**

> Classroom prototype only. It is not a medical or safety-certified monitor and cannot replace direct adult
> supervision. Tests use a fixture and licensed prerecorded audio, never an infant.

## 1. Objective
Monitor room temperature, humidity and light, detect likely baby crying on the RT-Spark (STM32F407ZGT6) with
STM32Cube HAL + FreeRTOS firmware built in PlatformIO, alert locally (LCD, LEDs, buzzer, keys) and notify a
caregiver's Android phone through a protected local backend.

## 2. Architecture and data flow
See `docs/architecture.md` (decisions D1–D9), `docs/firmware_design.md` and `docs/diagrams.md` (system,
crying→notification sequence, ML pipeline, pin map, approval gate). Device: 6 FreeRTOS tasks (audio 6, sensor 5,
monitor 4, ui 3, net 2, health 1) with one monitor queue, mutex-protected state snapshot and a RAM retention queue,
DMA→task notifications. Uplink: RW007 (SPI, raw Ethernet frames) → lwIP 2.2.1 → Mbed TLS 3.6.8 (TLS 1.2,
ECDHE-ECDSA-AES128-GCM, pinned private CA, IP SAN check) → HTTPS POST every 5 s to FastAPI + SQLite on the laptop →
Android app (HTTPS polling, system notifications).

## 3. Component inventory and external-module justification
`docs/hardware/inventory.md`. No hardware purchased. The assignment asks for an **external** microphone; the board's
onboard electret capsule M1 (on the ES8388 codec) is used instead. It is physically fitted (HW-03 photo) and its
capture path responds on hardware (§7), but **instructor acceptance of the onboard microphone is [PENDING]**
(`docs/audio_microphone_decision.md`).

## 4. Wiring / pin diagram
`src/bsp/board_pins.h`, the inventory table (schematic HW1.1 sheet references) and the pin-map diagram
(`docs/diagrams.md` §4). Sensor locations verified against the vendor layout photo (`docs/hardware/hw02_operator_sheet.md`).
LED naming: PF11 (net GPIO_LED_B) is **yellow** on this board (HW-03 observation, finding F2; code and docs renamed).

## 5. Board manifest, build and flashing
Custom manifest `boards/rt_spark_f407zg.json`; linker script with CCM heap; FreeRTOS V10.3.1. HW-01 (2026-11-18):
identity dev 0x413 rev 0x101F, 1024 KB; upload Verified OK; 3 tasks, blink period 500 ms ± 1 µs, lateness 0 µs
(`evidence/hardware/proof_20261118T1228Z/`). Every upload is an approved, hash-pinned batch with a read-only flash
pre-check (`tools/build/upload_guard.py`, `tools/hw/probe_readonly.py`). Product-test image: `env:netmute` ELF
`63b2be03…` (HW-04; buzzer boots muted; archived and hash-pinned). **Currently installed (since HW-08, confirmed
byte-for-byte by the read-only probe in HW-09): the diagnostic capture image `env:netfeat_c3` ELF `c0518509…`** — netmute
configuration + feature dump (`#FEAT`, features only, no audio) + BMFEAT2 extractor + `#ALM` trace, running the
baseline weights. It is not a product image; demonstrating product behaviour needs an approved re-upload of the
HW-04 image.

## 6. Firmware and real-time results
**Offline image, HW-02 (13 min, `evidence/hardware/hw02_20261118T1333Z/hw02_check.json`, 17/17 checks):** codec ES8388
ACK + 15/15 register read-backs; ICM-20608 WHO_AM_I 0xAF; AP3216C and AHT21 initialised; LCD ID 0x81B3;
49,225 audio DMA halves, 0 overruns / 0 DMA errors; audio 4,115 µs median / 4,130 µs max per 1.024 s window;
audio task 25 % CPU, idle 70 %; heap minimum 31,112 B of 48 KB; sensor period max 104.1 ms.
**Network image under network load, HW-06 (22 min, `evidence/hardware/hw06_20261119T1559Z/checks.json`):** window period
1,024 ms (1,287 windows), processing 4,226 µs median / 4,231 µs max; 83,175 DMA halves with 0 overruns / 0 DMA errors;
heap minimum 18,968 B; lowest stack margin 86 words (audio; others 149–318); sensor period max 104.4 ms (lateness
≤ 3.5 ms); UI period max 63.2 ms; 0 I²C errors; 0 monitor-queue drops.
**Sensing with controlled changes, HW-03 step E:** fingertip on the AHT2x +2.15 °C / +4.6 % RH; covering the AP3216C
→ proximity 1023 and obstruction events; tilting the board 62.6° → `device_moved`. A light change could not be
demonstrated (dark room). The humidity alarm (85 % for 60 s, off below 82 %) was raised by real room humidity in
HW-02, HW-05 and HW-06.
**Local alerts and keys:** LCD 3 pages in the dark charcoal/mint palette (HW-05 photo; contrast ≥ 5.74:1,
`docs/hardware/lcd_dark_palette.md`); red/yellow LEDs; announced buzzer test heard and stopped by DOWN (HW-03); single
registration per key press after the F3 fix (HW-05: exactly 3 RIGHT + 1 LEFT).
**Restart (HW-03 step J):** cold start rejoined Wi-Fi on the first attempt and reported boot and Wi-Fi-restored
events; 64 queued unsent items were lost at power-off (RAM queue by design; no events were dropped while powered).

### Findings from hardware testing and their status
| id | finding (session found) | fix | hardware status |
|---|---|---|---|
| F1 | event lost when a near-full upload was confirmed (HW-03) | confirm exactly the records sent | **verified** HW-05 F: R1–R6 PASS, outage event delivered |
| F2 | LED named blue is yellow (HW-03) | naming only | resolved (observation) |
| F3 | keys registered twice (HW-03) | both-edge debounce | **verified** HW-05 D |
| F4 | microphone input flat — firmware read the headset slot (HW-03) | classifier input = left I2S slot (LINPUT1 = M1) | **response verified** HW-05 R (§7) |
| F5 | test alarm latched ALERT (HW-03) | one re-triggerable condition | **verified on the device trace** HW-08 D (G rev 3): test-alarm count 0→1, never > 1, expired 10.002 s after the 2nd press, with the humidity alarm active. Scope: diagnostic image `netfeat_c3` (same alarm source + `#ALM` trace), judged on the serial trace — not observed on the LCD/phone and not on the product image (HW-05/06/07 attempts were not evaluable) |
| F6 | no Wi-Fi rejoin after link loss (HW-03) | use a reported CONNECT; reset the module after 2 failed joins | **verified** HW-06 H: rejoin 116 s after the router returned |
| F7 | (code review, 2026-11-20) firmware never fills telemetry `faults`, so the app's "Audio fault" crying-tile message cannot appear; board label "Fault" and the audio-fault alert still work | backend derives active faults from the device's own fault events of the current boot (`backend/app/alerts.py` `active_faults`, `main.py` status) — no board upload | **fixed offline** (backend tests: start, recovery, partial recovery, order, new boot; app JVM test `audioFaultIsACryState`); no hardware fault induced |
| O1 | 232 s upload gap ~50 s after the Wi-Fi recovery (HW-06) | none (cause not confirmed; no data lost; self-recovered) | open observation (`…/hw06_20261119T1559Z/FINDING_O1_…md`) |

## 7. Cry detection pipeline
`docs/ml.md`. Data: ESC-50, donateacry-corpus, Mini LibriSpeech, 9 licensed music recordings (librosa examples) and
synthetic room tone; group-disjoint train/validation/test split. Features BMFEAT1 (72 values per 1.024 s window, same
C code on device and in Python). Model selected on validation only: **MLP 72→32→1, id cry-a021629081, threshold 0.94,
FROZEN 2026-11-18 16:55 UTC.**
**Offline independent test (run once after the freeze; dataset audio, digital path — not on-device):** clip level
with the firmware 2-of-3 rule — clean P 0.99 / R 0.81 / F1 0.89 (1 false positive in 440 non-cry clips); device-like
augmentation P 0.94 / R 0.77 / F1 0.85 (5/440). Missed cries are the main weakness.
**Microphone capture on hardware (HW-05 step R, `evidence/hardware/mic_20261119T1426Zm/`):** classifier input = left
slot in every window; 1 kHz tone at the laptop speaker raised the input level ×21.7 (+26.7 dB) and the frozen level
feature by 6.18 nats; hand claps ×7.8 (+17.9 dB) in 7 of 8 windows; headset slot flat; 0 capture errors, 0 stuck,
0 clipped. Setup deviation: the speaker distance was estimated (~40 cm), not measured. This shows **capture and
response only — not cry detection.**
**On-device evaluation HW-07 — PROVISIONAL (onboard microphone M1; instructor acceptance pending; does not satisfy the
external-microphone requirement)** (`evidence/hardware/hw07_20261119T1713Z/SESSION.md`): 24 cry + 37 non-cry trials (15 speech, 2 music, 15 household, 5 silence),
0 invalid. Device decision (frozen model, thr 0.94, 2-of-3): TP 6, FN 18, FP 0, TN 37 → precision 1.00, **recall 0.25**,
F1 0.40 (offline test: recall 0.81/0.77). Notification: 6/6 detected cries delivered, 0 delivery failures; playback →
phone 6.0–10.3 s (median 9.0 s), device cry event → phone 2.6–5.5 s (median 4.3 s); capture-to-notification not
measured (OS audio-output delay unknown). Setup: laptop speakers 100 %, 29.7 cm (A4), recorded clips, one room.
HW-07 is now a **USED** evaluation: its observations informed later development.
**Development after HW-07 (2026-11-20, `docs/ml.md` last section):** the same frozen model detects 24/24 of those cry
clips through the digital path, so the loss is acoustic: at 29.7 cm the cry reached the microphone ≈ 20 dB weaker than
in the files, only a few dB above room noise; an absolute voicing gate in the extractor made faint cries lose their
pitch cues. Two candidates trained on a simulated playback path (predeclared benchmark, train-split CV, validation
scored once) did **not** pass the predeclared export rule (best simulated recall 0.73 at 4.3 % false alarms vs the
baseline's 0.62 at 3.9 %); no candidate is installed or proposed.
**Board-domain captures and candidates C3D–C3G (2026-11-20/21; `docs/ml.md`, `ml/c2/BENCHMARK.md`):** HW-08 captured
BMFEAT2 board features of train/val clips at 29.7 cm (t30 110 trials, reduced validation v30f 40 trials) plus 104 min of selected
ambient (room) data; HW-09 captured 16 new training and 20 new validation cries + 4 ambient trials at nominal
~30 and ~35–36 cm (laptop edge to board edge; speaker-to-microphone distance unknown; deviations in its SESSION.md).
Each candidate's method, selection rule and acceptance criteria were declared before training; selection used
training data only. C3D: v30f recall 8/15, 1/25 false alarms, then room-tone fragility found (34 room-noise alarms/h)
→ not exported. C3E (ambient negatives): 0 room-noise alarms but v30f recall 6/15 → failed. C3F (+ HW-09 cries):
failed its cross-validation criterion (recall 31/56 = 55 % < 70 % under the room-noise caps) → not validated.
C3G (audit-based single change: class balance per domain): no rule point met the caps → failed criterion (a); per-domain
balance raised room-noise alarms (5–7 per hour vs C3F's 0–4) instead of lowering them. A training-label audit found
3 of 231 board training cry windows with no cry sound under any playback alignment (faint crying was kept as cry);
C3H, which excluded only those 3, reached 36/56 = 64 % under the caps → also failed criterion (a). C4 (2026-11-27; short-time spectral patches from the firmware frame front end, prompted by the HW-10 raw-audio snapshots) found no rule point within the false-alarm caps in cross-validation (lowest: 10.7 % playback, 7.1 % clean) → failed; C5 (C4 + one-second context + fold-internal hard negatives) lowered this to 4.5 % / 3.9 % but still above the 2.5 % / 1.5 % caps → failed; neither was validated. The HW-09 validation blocks
and the reserved ambient holdout were therefore never scored and remain unused.
**No candidate is exported or installed; the only on-device cry result remains HW-07 (PROVISIONAL, recall 0.25).**

## 8. Backend, security, app
Backend tests, loopback TLS self-test, host build of the firmware TLS client (incl. negative cases) and host
end-to-end contract: `evidence/offline/`. **On the board:** HTTPS uploads with the pinned CA in HW-03…HW-06
(e.g. HW-06: 3 handshakes, 0 handshake failures; `evidence/hardware/hw06_20261119T1559Z/serial.log`).
Android app (`android/`, SDK 36, minSdk 26): APK `63022c78…` installed on the Realme 5 (Android 10); live values,
board online and device-moved alert shown against the real backend (HW-03 step D); real-backend status, events,
readings and settings (`evidence/phone/ui_apk_63022c78/`); acknowledge from the app reached the board
(`#ACK,remote`, HW-03 G). One **button-triggered** test-alarm trial: UP press → backend alert +1.7 s → phone
notification +4.2 s (offset-corrected; HW-03 G, erratum in its SESSION.md). This is not crying-to-notification
evidence (E2 [PENDING]). Firewall: one inbound rule (TCP 8443, Wi-Fi, local 192.168.0.104, from 192.168.0.0/24, backend interpreter only;
configured for the Public profile — `docs/hardware/network_setup.md`).

## 9. Testing and evaluation summary
| area (PDF p.5–6) | status |
|---|---|
| E1 audio classification ≥20/≥20 | offline test (§7); **on-device PROVISIONAL** (HW-07, onboard mic): 24/37 trials, recall 0.25, 0 FP; compliance pending instructor decision |
| E2 ≥10 notification trials | **PROVISIONAL** (HW-07): 24 cry trials, 6 detected, 6/6 delivered; event → phone 2.6–5.5 s; capture → notification not measured |
| E3 onboard sensing with controlled changes | done: T/RH, proximity, motion (HW-03 E); light 0 → 609–928 → 0 lux with bright/dark events (HW-07 T2) |
| E4 real-time firmware (tasks, periods, heap, stacks) | done: HW-02 offline image, HW-06 under network load (§6) |
| E5 Wi-Fi loss / recovery | done: backend outage HW-05 (R1–R6), router Wi-Fi outage HW-06 (R1–R7); observation O1 |
| E6 UI: history, stale, ack, restart, states | partial: history/settings/ack/restart/normal+alert shown; fault state verified offline only (reporting path; no real fault induced); stale indication: server stale at +20 s and offline alert at +31.2 s after power-off (HW-07); phone screen recording kept by the user, not yet in the evidence folder |
| E7 reference instrument comparison | **UNAVAILABLE** (no instrument; recorded HW-07) |
| unit tests / static analysis | `evidence/offline/offline_checks_20261119T155805Z_hw06r2.json` ALL PASS |
| F5 stuck test alarm | **verified on the device trace** (HW-08 D, diagnostic image; see §6 for scope) |
| cry-detection improvement | candidates C2–C5 documented; C3D passed its original screen but was withheld after room-noise diagnostics; the other candidates failed; none exported (§7) |

### Remaining before submission (2026-11-21)
| item | owner | state |
|---|---|---|
| Student fields: last name, first name, date, subject/section (report header, README, demo title) | user | **MISSING** |
| Instructor decision on the onboard microphone M1 vs the required external module (R13; E1/E2 compliance) | user / instructor | **BLOCKED** |
| Demo video (`docs/report/demo_video_script.md`); product-behaviour shots need an approved re-upload of the HW-04 image | user (+ approval) | PENDING |
| HW-07 phone stale/offline screen recording copied into `evidence/hardware/hw07_20261119T1713Z/` (E6/R32) | user | PENDING (optional) |
| Acknowledge-all APK `android/dist/ack_all_54ce34b1.apk` install + phone check | Codex | PENDING |
| Git repository, commits, tag (R5, D-1) | Codex | PENDING |
| Improved on-device cry detection | — | **not achieved**: no candidate passed its predeclared criteria (§7) |

## 10. Safety, privacy and limitations
Test images (`env:netmute`) boot with the buzzer MUTED; alarm logic, LCD, LEDs, events and phone notifications are
unchanged, every would-be buzzer change is logged (`#BUZ`), and only LEFT+DOWN on the board unmutes it. The product
image `env:net` has no mute. No audio is stored or transmitted; only events/readings over TLS. Certificate validity
dates are not checked on the board (no trusted clock). Proximity = obstruction only; IMU = device movement only.
Queued events are kept in RAM: they survive network outages (verified) but not a power cycle (HW-03 J). After a
router restart an upload gap of 232 s occurred once without data loss (O1, cause unconfirmed). The onboard microphone
substitutes the required external module pending instructor acceptance. The board currently holds the diagnostic
capture image (§5), whose BMFEAT2 features with baseline weights are not a validated product classifier. The only product-baseline on-device evaluation is HW-07 (PROVISIONAL recall 0.25 at 29.7 cm). Mbed TLS 3.6 LTS support ends 2027-03-28.

## 11. References
STM32F407 RM0090/DS8626; Spark-1 schematic HW1.1 and vendor BSP (Apache-2.0); RT-Thread rw007 (Apache-2.0);
Mbed TLS; lwIP; FreeRTOS; datasets per `ml/manifest/sources.csv`.
