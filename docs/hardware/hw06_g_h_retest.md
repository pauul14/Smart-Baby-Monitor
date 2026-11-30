# HW-06 — stuck-alert check G (F5) and Wi-Fi recovery H (F6) on the INSTALLED HW-04 image (NO upload)

**Status: PREPARED (revision 2: G timing rule separated and declared), NOT APPROVED, NOT EXECUTED.** Only the two checks left open by HW-05 (G not evaluable because the
humidity alarm was active; H not run because of the mains power outage). Nothing that passed is repeated (R, D, F,
HW-03 passes). No rebuild, upload, debugger reset/halt, codec/gain change, microphone/speaker playback or
acoustic/cry evaluation. Buzzer muted throughout. Image: HW-04 netmute ELF `63b2be0321d4…` / BIN `9af524a4…`.

## 1. What is new since HW-05 (offline only)
| item | change | check |
|---|---|---|
| G tool | `tools/hw/stuck_alert_check.py`: reads the session log + backend database **read-only**; G0 precondition (30 s `normal`, fresh telemetry) → else **NOT EVALUABLE** without asking for any key press; G criteria revision 2 (§2): F5 on the device clock, observation within a derived allowance, original 15 s comparison reported separately; continuous backend sampling (operator speed cannot bias it) | `tests/tools/test_stuck_alert_check.py` (25, incl. boundaries and a report-phase sweep) |
| mic tool S3 gap (HW-05) | a distance answer stating uncertainty ("idk", "about", "~", "?" …) ends S3 at once (never re-asked into a pass); a valid distance also needs `measured` typed. Not used in HW-06 | `tests/tools/test_mic_response.py` (51) |
| humidity note | after a **fresh power-on** the rh_high alarm starts only at ≥ 85 % held for 60 s (`CFG_RH_HIGH_PCT`, `CFG_ENV_DWELL_MS`); it clears below 82 %. G is evaluable as long as no room alarm starts (last reading before the outage: 84.7–84.9 %) | — |

Offline (revision 2): `evidence/offline/offline_checks_20261119T155805Z_hw06r2.json` ALL PASS (host core 16,619 checks,
M3 validation 93, tools 154, backend 13, net/TLS 6, ML 8, cppcheck, TLS self-test); not rebuilt; ELF still 63b2be03…; FROZEN OK.

## 2. Sequence (you switch power ON once and OFF once)
| # | who | step | pass / evidence |
|---|---|---|---|
| A | YOU | mains and router stable for a few minutes; laptop on mains and on your home Wi-Fi; USB-DBG in with SW1 OFF; laptop speaker muted (nothing is played); phone monitoring OFF; then SW1 **ON** once | "on" |
| B | AUTO | FROZEN OK; one ST-LINK; laptop IP 192.168.0.104; capture started at once; backend started; read-only probe `netmute-hw04` (no reset, no halt); `#ID` build `Nov 19 2026 19:52:46`, model, thr 0.94, net=1, buz=muted; `#HEALTH` with audio counters advancing and 0 capture errors; live `#AUDLVL`. **Known limitation, declared in advance:** the boot-only lines (`#BOOT`, `#AUDIO`, sensor/LCD init) are printed before the ST-LINK port exists and are recorded UNAVAILABLE, exactly as in HW-05 | probe PASS, identity |
| G | YOU + AUTO | `stuck_alert_check.py` in **your terminal**: G0 checks for 30 s that the board is NORMAL. If not (a room alarm is active) → G **NOT EVALUABLE**, recorded, go on to H. If yes: UP, ~3 s, UP again, no other key; photo of the ALERT screen; Enter; the tool waits until ~40 s after the 2nd press; you type what page 1 shows | G1, G2, G3a–c, G4, G5 PASS (below) |
| H | YOU (own terminal) | Wi-Fi outage (F6): `resilience_runner.py --scenario wifi`: router Wi-Fi OFF; UP then DOWN; 150 s; router ON; wait for R1–R7. This laptop is offline meanwhile, so Claude cannot answer until it is back | R1–R7 PASS (R5: `#NET,link=up` ≤ 240 s after the router is back) |
| K | AUTO, then YOU | shutdown (§4) | — |

### G criteria — revision 2, declared before any G run on this image
**Why the HW-04/HW-05 G3 text was inconsistent:** "backend `normal` ≤ 15 s after the 2nd press" mixes the F5
requirement (the test condition expires) with reporting latency. The device expires TEST at last press + 10 s, then the
next status snapshot comes up to one report interval later, then the post must reach the database. With median timing
a **correct** device is seen on the backend 10.5–15.5 s after the press and misses 15 s at **17 of 209 report phases
(8.1 %)** (`test_phase_sweep_documents_the_original_rule_inconsistency`); slower posts make it worse.

**Separation:** every telemetry snapshot carries the device uptime (same 1 kHz tick as `#KEY … t=`) and the backend
stores it with the snapshot's state (`devices.last_uptime_ms`). The F5 requirement is therefore checked on the
**device clock**, with no transport or sampling latency; only the end-to-end observation uses a derived allowance.

Observation allowance (`tools/hw/stuck_alert_check.py` docstring; data `evidence/offline/g3_timing/`):
| term | value | source |
|---|---|---|
| T_A alarm duration | 10.000 s | `CFG_TEST_ALARM_MS`; `test_until = press tick + 10000` (`task_monitor.c:159`) |
| L_MON expiry check | 0.250 s | monitor queue wait ≤ 100 ms (`task_monitor.c:207`) + 150 ms margin for loop work / mutex waits (not instrumented) |
| W_MAX wait for next snapshot | 9.565 s | 5 s service loop + build + previous post (`task_net.c:38-48`); max of 443 consecutive successful report intervals, HW-04 + HW-05 (median 5.225 s, p99 5.809 s) |
| D_MAX snapshot → database | 4.515 s | slowest successful post implied by that interval (9.565 − 5.050 s); `#NETSTAT` median 0.216 s; failed posts (15 s time-outs during the router/power failure) excluded: they never write |
| S_MAX checker sampling | 0.550 s | 0.5 s poll + read |
| **A_OBS** | **24.88 s** | sum of maxima (conservative; fixed before the run, not fitted to any G data) |

| check | rule |
|---|---|
| G0 | precondition: backend status `normal` and fresh (≤ 15 s) for 30 s — else NOT EVALUABLE (not a FAIL, not a PASS) |
| G1 | exactly two `#KEY,UP`, no other key |
| G2 | exactly two `test_alarm` events (one per press) |
| **G3a** held (F5, device clock) | every snapshot with uptime in [t2, t2 + 10 s) is `alert` (≥ 1): the 2nd press re-armed the timer |
| **G3b** expired (F5, device clock) | the first snapshot with uptime ≥ t2 + 10.25 s is `normal`: one condition, nothing latched |
| **G3c** observed (end-to-end) | the backend shows `normal` ≤ A_OBS = 24.88 s (host clock) after the 2nd press |
| G4 | every snapshot in [t2 + 10.25 s, +15 s] is `normal`, coverage ≥ 15 s (device clock) |
| G5 | you read NORMAL on LCD page 1 after the wait |
| *reported separately* | **original 15 s comparison** (HW-04/HW-05 text) with its measured value; kept in `report.json` as `original_15s`; **not part of PASS** |
Boundary tests: `tests/tools/test_stuck_alert_check.py` (24 + sweep): normal exactly at T_A allowed, 1 ms earlier =
premature; alert inside L_MON allowed, 1 ms after = latched; hold 14.999 s fails, 15.000 s passes; relapse fails;
first-press-timer expiry fails G3a; A_OBS exact passes, +20 ms fails; original 15.0 s exact is "met". The tool waits
until 2nd press + 40.3 s before the LCD question (expiry + hold observed on the backend).

Durations: A–B ≈ 7 min, G ≈ 2–3 min, H ≈ 8–10 min, K ≈ 5 min → **≈ 25 min**.

## 3. Stop conditions (any → stop, record, go to K; no retry)
Probe not PASS / flash ≠ HW-04 image; identity mismatch (build, model, threshold, `buz=muted`); any `#BOOT` after the
capture started; `#FATAL`; `#BUZ … muted=0`; laptop IP ≠ 192.168.0.104 outside step H's own outage (and R7 after
it); mains failure; TLS verification failure; Wi-Fi: no `#NET,link=up` within 240 s after the router is back; heat or
smell; you say stop. G NOT EVALUABLE is not a stop (H still runs). No upload, rebuild, reset/halt, codec change,
re-run of G or H, or criteria change in this session.

## 4. Shutdown (K)
1. AUTO: `check_main_log.py` (runtime checks; boot-only items recorded unavailable). 2. YOU: SW1 **OFF**.
3. AUTO: `STOP_CAPTURE`, backend stopped, no tool running. 4. AUTO: `evidence/hardware/hw06_<S>/SESSION.md`, RESUME.md.

## 5. Commands
```powershell
$py = ".\.venv\Scripts\python.exe"; $d = "evidence\hardware\hw06_<S>"; $log = "$d\serial.log"
& $py tools\hw\serial_capture.py --auto --seconds 10800 --stop-file $d\STOP_CAPTURE --out $log
& $py backend\run_server.py --config backend\config.local.toml
& $py ml\freeze.py --verify
& $py tools\hw\probe_readonly.py --expect netmute-hw04                     # read-only; no reset, no halt
# G - YOUR terminal:
.\.venv\Scripts\python.exe tools\hw\stuck_alert_check.py --session <S>g --log $log --expect-build "Nov 19 2026 19:52:46"
# H - YOUR terminal:
.\.venv\Scripts\python.exe tools\hw\resilience_runner.py --scenario wifi --session <S>w --log $log --server-ip 192.168.0.104 --outage-s 150
& $py tools\hw\check_main_log.py $log --json $d\checks.json
New-Item $d\STOP_CAPTURE
```
No `pio` command; the upload guard has no HW-06 batch.

## 6. Approval text
> I approve HW-06 (`docs/hardware/hw06_g_h_retest.md`) exactly as documented, with NO upload, rebuild, debugger
> reset/halt, codec change, sound playback or acoustic/cry evaluation, on the installed HW-04 image (ELF 63b2be03…):
> A power-on, B preflight with the read-only probe netmute-hw04 and identity checks (boot-only lines recorded
> unavailable), G with `stuck_alert_check.py` using G criteria revision 2 as declared (G3a/G3b on the device clock,
> G3c within A_OBS = 24.88 s; the original 15 s comparison reported separately and not part of PASS; NOT EVALUABLE if
> the board is not NORMAL for 30 s), then H Wi-Fi outage in my own terminal, then shutdown K. The buzzer stays muted.
> Stop on any §3 condition. No retry, re-run, extra upload, reset, halt, criteria change or peripheral experiment.
