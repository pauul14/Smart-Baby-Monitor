# HW-07 — one no-upload evidence session: F5 → light change → PROVISIONAL cry evaluation → stale state

**Status: PREPARED, NOT APPROVED, NOT EXECUTED.** Board OFF. Image already installed: `env:netmute` ELF
`63b2be0321d4…` / BIN `9af524a4…` (HW-04). **No upload, rebuild, debugger reset/halt, codec/gain change, model or
threshold change, purchase, or repeat of passed tests.** Buzzer muted throughout (no buzzer step). Never an infant.
Optional router/ARP investigation (O1, T5) is deferred.

## 1. What this session can and cannot establish
| step | requirement | outcome types | what it does NOT establish |
|---|---|---|---|
| T1 F5 stuck test alarm | R11 / F5 | PASS / FAIL / **NOT EVALUABLE** (room alarm) | — |
| T2 controlled light change | R8, E3 (light) | PASS / FAIL | absolute lux accuracy (no reference meter) |
| T4 cry classification + cry→notification | E1, E2, R15, R16, R30 | counts, confusion matrix, P/R/F1, failures, two timing intervals | **external-microphone compliance** (onboard M1; instructor acceptance pending), real infant performance, the OS audio-output delay |
| T3 phone stale/offline state | R32, E6 | screen recording | — |
| fault state | R21, E6 | offline only (§6) | detection of a real sensor/audio failure on the board |
| E7 reference comparison | E7 "where available" | done, or recorded **UNAVAILABLE** | — |

**T4 is PROVISIONAL engineering evidence** (onboard microphone). Every T4 output carries the label: "audio captured by
the board's ONBOARD microphone M1 … instructor acceptance of M1 is pending. These results do not satisfy the
external-microphone requirement." The report will present it that way.

## 2. Setup that must be true before T4 (checked by the tool before any clip plays)
| item | required value | how it is checked |
|---|---|---|
| output device | **Speakers (Realtek(R) Audio)** — the laptop's built-in speakers; no Bluetooth speaker / headphones connected | Windows default endpoint name + form factor (`tools/hw/audio_endpoint.ps1`) **and** you type `laptop speakers` |
| volume | **100 %** Windows master volume | Windows readout **and** you type `100`; re-read before **every** clip — any change stops the run |
| distance | **40 cm, measured with a ruler or tape measure**, from the laptop speaker grille nearest the board to the microphone capsule M1 (round black capsule between the CAN terminal and the 3.5 mm jack) | you type `40 cm`, then `measured`; any "about/idk/~/?" answer stops the run before playback |
| no ruler/tape? | use one A4 sheet's long edge (29.7 cm) and approve **30 cm** instead | same checks with 30 cm |
| unmuted | only from the start of T4 to its end | Windows readout at start and before every clip |

Why 100 % (declared before the run, not adjusted afterwards): the test clips play at median −21 dBFS RMS (cry),
−20 to −26 dBFS (speech, music, household). At 50 % Windows applies −10.51 dB (measured 2026-11-19). From the HW-05
tone measurement (−3.9 dBFS at 100 %, ≈ 40 cm → classifier-input RMS 1,647 vs room 76), a median cry clip is
estimated at ≈ 225 RMS at 100 % (≈ +9 dB above the room) but ≈ 67 at 50 % — below the room noise — so 50 % would
mostly evaluate room noise. Estimate only (not measured for clips); the model and threshold stay frozen.

## 3. Sequence (you switch power ON once and OFF once)
| # | who | step | pass / evidence | time |
|---|---|---|---|---|
| A | YOU | checklist §7 items ready; USB-DBG in, SW1 OFF; laptop on mains, home Wi-Fi; speaker muted; phone monitoring OFF; then SW1 **ON** | "on" | 2 min |
| B | AUTO | capture, backend, FROZEN OK, read-only probe `netmute-hw04`, `#ID` build `Nov 19 2026 19:52:46`, model `cry-a021629081`, thr 0.94, net=1, buz=muted; audio counters, 0 capture errors (boot-only lines unavailable, as declared before) | probe PASS 8/8, identity | 5 min |
| T1 | YOU + AUTO | `stuck_alert_check.py`: waits until ≥ 90 s board uptime (bounded ≤ 100 s; room alarms need 60 s dwell), then 30 s NORMAL check. Not NORMAL → **NOT EVALUABLE**, no key press, go on. NORMAL → UP, ~3 s, UP; photo of ALERT; Enter; ~40 s; type what page 1 shows. A room alarm starting during G → NOT EVALUABLE | G criteria rev. 2 (`hw06_g_h_retest.md` §2); original 15 s result reported separately | 1.5–4 min |
| T2 | YOU + AUTO | `light_check.py`: base 20 s → phone flashlight ON 10–15 cm above the AP3216C (not touching) 25 s → flashlight OFF (+ room light OFF if the base reading was > 10 lux) 25 s | L1–L5 | 3 min |
| T4 | YOU + AUTO | phone monitoring **ON**; laptop placed and **measured**; volume 100 %; unmute; `evaluate_acoustic.py` (S1–S4 setup, then 61 trials); room quiet, nobody speaks; mute at the end | counts §4 | 5 min setup + 35–50 min |
| T3 | YOU | phone: start a **screen recording** of the app Home (clock visible) → SW1 **OFF** (this is also shutdown K) → keep recording 60 s: Online → "board data stale" (20 s) → "Offline" (30 s); then monitoring OFF | recording file | 2 min |
| K | AUTO | check_main_log, stop capture/backend, records | — | 3 min |
Total ≈ 60–75 min. Order is fixed: T1 needs a settled, alarm-free board; T2 before T4 so the phone light is not needed
during listening; T3 is the shutdown itself.

## 4. T4 counts and durations (unchanged; nothing is re-run)
`ml/manifest/playback_test.csv`, split = test only (independence and minimums checked by the tool):
24 cry (165.8 s) + 32 non-cry: 15 speech (113.6 s), 2 music (60.0 s), 15 household (75.0 s) + 5 live-silence trials
(8 s) = **61 trials**. E1 needs ≥ 20 accepted cry and ≥ 20 accepted non-cry; E2 needs ≥ 10 cry *trials* (not
successes). After every device cry start the tool waits 65 s (60 s suppression + margin) and up to 60 s for the phone
receipt. Outcomes per trial: correct_reject, no_detection, false_positive_*, detected_delivered /
_alert_no_receipt / _no_backend_alert, invalid (< 3 valid windows) — all kept. Timing: playback→notification and
device-cry-event→notification; the OS audio-output delay is unmeasured (no bound claimed). A setup change mid-run stops
the run; completed trials are kept and the run is INCOMPLETE (no re-run in this session).

## 5. Stop conditions (any → stop, record, go to T3/K; no retry)
Probe not PASS / flash ≠ HW-04 image; identity mismatch (build, model, thr, buz=muted); any `#BOOT` after capture
start; `#FATAL`; `#BUZ … muted=0`; laptop IP ≠ 192.168.0.104; mains failure; TLS failure; T4 setup rejected (device,
volume, unmeasured distance) or changed mid-run; heat or smell; you say stop. T1 NOT EVALUABLE is not a stop.

## 6. Fault state (R21/E6) — bounded verification without inducing a fault
Method (offline, done 2026-11-20): `backend/tests/test_api.py::test_fault_state_reporting_path_as_the_firmware_sends_it`
feeds the telemetry the firmware sends when its monitor enters fault (`state="fault"`, `faults=[]`, `sensor_fault`
start with detail `aht21`; `task_monitor.c:75-82`, `task_net.c:50`) and checks: backend status `fault`; one open
**high-priority** `sensor_fault` alert naming the sensor; resolved by the end event. Code review: the app labels the
board "Fault" when `state == "fault"` (`Dashboard.kt:98`); the LCD prints FAULT for that state (`task_ui.c:220`).
**What this proves:** the reporting/alerting path from a fault state to the backend and the app's board label.
**What it does not prove:** that a real sensor or microphone failure is detected by the drivers on the board, its
timing, the LED pattern, or recovery on hardware. No hardware fault is induced in HW-07.
**Code-review finding F7 (no change proposed in HW-07):** the firmware never fills the telemetry `faults` list
(`task_net.c:50`), so the app's specific crying-tile message "Audio fault — the board can't listen"
(`Dashboard.kt:94,112`) can never appear: during a real audio fault the board label shows "Fault" and a high-priority
"Monitor microphone/audio fault" alert is raised, but the crying tile would still read "Listening on the board".
**Fixed 2026-11-20 before HW-07 (backend only, user-requested):** `/status` `faults` now lists the faults active in the current boot, derived from the device's own `sensor_fault`/`audio_fault` start/end events (`backend/app/alerts.py` `active_faults`); the app then shows "Audio fault" (`audioFaultIsACryState`). Offline: `evidence/offline/offline_checks_20261119T171255Z_f7.json` ALL PASS. Firmware/model unchanged.

## 7. Operator checklist (prepare before asking for power)
- [ ] ruler or tape measure (or one A4 sheet → then approve 30 cm); board and laptop on one table
- [ ] phone: app open, notifications allowed, flashlight works, screen recorder available; monitoring OFF until T4
- [ ] laptop on mains, home Wi-Fi (192.168.0.104), Bluetooth speaker/headphones disconnected, speaker muted
- [ ] room: as it normally is (fans/AC on or off — do not change during T4); able to switch the room light off for T2
- [ ] humidity: T1 needs it below 85 % at power-on (running the AC beforehand is your choice; not required)
- [ ] ~75 min with nobody speaking near the board during T4 (~45 min)
- [ ] reference thermometer/hygrometer: available? If not, E7 is recorded **UNAVAILABLE** (no purchase)

## 8. Commands (`<S>` = session stamp)
```powershell
$py = ".\.venv\Scripts\python.exe"; $d = "evidence\hardware\hw07_<S>"; $log = "$d\serial.log"; $b = "Nov 19 2026 19:52:46"
& $py tools\hw\serial_capture.py --auto --seconds 10800 --stop-file $d\STOP_CAPTURE --out $log
& $py backend\run_server.py --config backend\config.local.toml
& $py ml\freeze.py --verify; & $py tools\hw\probe_readonly.py --expect netmute-hw04
# T1, T2, T4 in YOUR terminal (they wait for Enter):
.\.venv\Scripts\python.exe tools\hw\stuck_alert_check.py --session <S>g --log $log --expect-build $b
.\.venv\Scripts\python.exe tools\hw\light_check.py --session <S>l --log $log --expect-build $b
.\.venv\Scripts\python.exe tools\hw\evaluate_acoustic.py --session <S>e --log $log --expect-build $b `
    --expect-device "Speakers (Realtek(R) Audio)" --expect-volume 100 --expect-distance-cm 40
& $py tools\hw\check_main_log.py $log --json $d\checks.json; New-Item $d\STOP_CAPTURE
```
No `pio` command; the upload guard has no HW-07 batch. Offline checks for this package:
`evidence/offline/offline_checks_20261119T170157Z_hw07.json` ALL PASS (host core 16,619, M3 93, tools 163,
backend 14, net/TLS 6, ML 8, cppcheck, TLS self-test); not rebuilt; ELF still 63b2be03…; FROZEN OK.

## 9. Approval text (fill the two choices)
> I approve HW-07 (`docs/hardware/hw07_evidence_session.md`) exactly as documented, with NO upload, rebuild, debugger
> reset/halt, codec/gain change, model or threshold change, or repeat of passed tests, on the installed HW-04 image
> (ELF 63b2be03…): A power-on, B read-only probe netmute-hw04 + identity; T1 F5 check (NOT EVALUABLE if the board is
> not NORMAL after ≥ 90 s uptime, no waiting beyond the bounded settle); T2 light check with my phone flashlight;
> T4 PROVISIONAL onboard-microphone cry evaluation (61 trials, counts unchanged) with laptop speakers "Speakers
> (Realtek(R) Audio)" at 100 % volume and a distance of **[40 cm with ruler/tape | 30 cm with an A4 sheet]**
> measured by me, unmuted only during T4, phone monitoring ON from T4 until the end of T3; T3 stale/offline screen
> recording during shutdown (SW1 OFF). Reference instrument: **[available: … | UNAVAILABLE]**. Buzzer muted
> throughout. Stop on any §5 condition. No retry, re-run, extra reset, criteria change or peripheral experiment.
