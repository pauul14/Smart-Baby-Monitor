# HW-08 — board-domain feature capture (train/val clips only) + F5 trace check — ONE upload

**Status: PREPARED, NOT APPROVED, NOT EXECUTED.** Board OFF; it holds the HW-04 image (63b2be03). This session
collects **training/validation data**; it evaluates nothing. Why: the overnight candidates (C2, C3) were developed on
a *simulated* playback path and failed the predeclared validation rule (`ml/c2/BENCHMARK.md`,
`ml/reports/c3_validation.json`); the remaining cause is the real speaker → room → microphone path at 30–40 cm, which
simulation only approximates. Real board-domain windows of train/val clips are the smallest legitimate next step.

## 1. Image (diagnostic capture image — NOT a model candidate)
| | |
|---|---|
| env | `netfeat_c3` = installed `netmute` configuration (buzzer boots MUTED) + feature dump (`#FEAT`, features only, never audio) + C3 extractor BMFEAT2 (voicing gate relative to a tracked noise floor; `src/cand_c3/features_c3.c`) + `#ALM` alarm-condition trace + `#FEATCFG` line |
| model | baseline weights `cry-a021629081` (trained on BMFEAT1) — live detections in this image are **not evaluated** |
| ELF SHA-256 | `c0518509ef0ac50ecec475a0017168728c8c83a148195d0798ee28bf7d6bef6c` |
| BIN SHA-256 | `250d29d52176c379fad388670269a1ef4c6ac916fea112ae63899627481113b5` (173,160 B) |
| sector map | load 0x08000000–0x0802A467 → **sectors 0–5**; erase span 0x08000000–0x0803FFFF (same as HW-04); untouched: sectors 6–11, option bytes, OTP, backup regs, W25Q64, RW007 |
| pin / guard | `evidence/hardware/prepared_HW-08.json`; `BM_APPROVED_BATCH=HW-08` (env `netfeat_c3` only), preflight `netmute-hw04` ≤ 20 min, G3 ELF = pin |
| contents check | strings present: `#FEATCFG`, `BMFEAT2`, `#ALM,t=`, `#FEAT`, `cry-a021629081`, `#AUDLVL`, `mod_resets`; absent: `#CRYCFG`, "not provisioned", synthetic credentials |
| fallback | HW-04 image (`evidence/hardware/images/netmute_20261119T133852Z_63b2be0321d4.*`, pin `prepared_HW-04.json`); restoring it needs its own approval |

## 2. Setup (checked by the tools before any clip plays)
Laptop speakers **"Speakers (Realtek(R) Audio)" at 100 %**, unmuted only during capture; distances measured with an
A4 sheet: **29.7 cm = long edge** (type `30 cm`) and **36.4 cm = diagonal** (type `36 cm`). Each value typed with its
unit, then `measured`; any "about/idk/~" stops the run before playback. Phone monitoring **OFF** (notifications from
the baseline model's live detections are irrelevant and would add phone sounds). Room as usual; nobody speaks.

## 3. Sequence (power ON once, OFF once)
| # | step | evidence | time |
|---|---|---|---|
| A | USB-DBG in, SW1 OFF (no ST-LINK), laptop on mains/home Wi-Fi, speaker muted, phone monitoring OFF → SW1 ON | — | 2 min |
| B | capture, backend, FROZEN OK, probe `netmute-hw04` 8/8 | probe | 5 min |
| C | **ONE upload** of the pinned `netfeat_c3` image (2 inherent resets); identity: `#ID … dump=1, buz=muted, model=cry-a021629081`; `#FEATCFG,extractor=BMFEAT2`; `#AUDIO` captured (the reset happens while capturing); `#HEALTH` 0 capture errors | upload log, serial | 5 min |
| D | **F5, G rev 3 (trace)**: `stuck_alert_check.py --trace` — UP, ~3 s, UP; the `#ALM` test count must go 0→1, never exceed 1, return to 0 at 2nd press + 10 s (+ ≤ 0.25 s) and stay 0 for 15 s. Judged on the device trace, so the humidity alarm no longer blocks it (rules: `tests/tools/test_stuck_alert_check.py` trace tests) | `stuck_<S>g/` | 2 min |
| E | capture TRAIN clips at **29.7 cm**: `playback_train.csv` (40 cry + 60 non-cry) + 5 live silences | `capture_<S>t30/` | ~20 min |
| F | capture VAL clips at **29.7 cm**: `playback_val.csv` (40 cry + 50 non-cry) + 5 silences | `capture_<S>v30/` | ~18 min |
| G | move the laptop to **36.4 cm** (A4 diagonal), re-measure; capture TRAIN clips again | `capture_<S>t36/` | ~20 min |
| H | capture VAL clips at 36.4 cm | `capture_<S>v36/` | ~18 min |
| K | shutdown: speaker muted, SW1 OFF, capture/backend stopped | `checks.json` | 5 min |
Total ≈ 95 min (E–H may stop after F if time runs out: 29.7 cm data alone is useful; record the stop).

## 4. What it can and cannot establish
Can: real board-domain BMFEAT2 windows for train/val clips at two measured distances (features only), for an
offline candidate C4 trained and selected **only** on train/val; F5 on hardware via the device trace.
Cannot: any detection accuracy, notification timing or external-microphone compliance. No test-split clip is played.

## 5. Stop conditions
Probe not PASS; guard refusal; identity mismatch (dump=1, buz=muted, model, BMFEAT2); any `#BOOT` other than the two
upload resets; `#FATAL`; `#BUZ … muted=0`; laptop IP ≠ 192.168.0.104; setup rejected or changed mid-run (the tool
stops; captured windows are kept); heat/smell; you say stop. No retry, extra upload, reset or halt.

## 6. Commands (`<S>` = session stamp)
```powershell
$py = ".\.venv\Scripts\python.exe"; $d = "evidence\hardware\hw08_<S>"; $log = "$d\serial.log"
& $py tools\hw\serial_capture.py --auto --seconds 14400 --stop-file $d\STOP_CAPTURE --out $log
& $py backend\run_server.py --config backend\config.local.toml
& $py ml\freeze.py --verify; & $py tools\hw\probe_readonly.py --expect netmute-hw04
$env:BM_APPROVED_BATCH = "HW-08"; & "$env:USERPROFILE\.platformio\penv\Scripts\pio.exe" run -e netfeat_c3 -t nobuild -t upload --disable-auto-clean
# (the pinned ELF/BIN are copied from evidence\hardware\images\prepared_netfeat_c3_c0518509ef0a.* into .pio\build\netfeat_c3 first; hash re-checked)
# YOUR terminal:
.\.venv\Scripts\python.exe tools\hw\stuck_alert_check.py --trace --session <S>g --log $log
.\.venv\Scripts\python.exe tools\hw\capture_training.py --session <S>t30 --log $log --manifest ml/manifest/playback_train.csv --expect-volume 100 --expect-distance-cm 30 --feature-version BMFEAT2
.\.venv\Scripts\python.exe tools\hw\capture_training.py --session <S>v30 --log $log --manifest ml/manifest/playback_val.csv --splits val --expect-volume 100 --expect-distance-cm 30 --feature-version BMFEAT2
.\.venv\Scripts\python.exe tools\hw\capture_training.py --session <S>t36 --log $log --manifest ml/manifest/playback_train.csv --expect-volume 100 --expect-distance-cm 36 --feature-version BMFEAT2
.\.venv\Scripts\python.exe tools\hw\capture_training.py --session <S>v36 --log $log --manifest ml/manifest/playback_val.csv --splits val --expect-volume 100 --expect-distance-cm 36 --feature-version BMFEAT2
```

## 7. Approval text
> I approve HW-08 (`docs/hardware/hw08_capture_session.md`) exactly as documented: ONE upload of the pinned
> `netfeat_c3` capture image (ELF c0518509…) to sectors 0–5 with its two inherent resets; A, B, C, the F5 trace check
> D, and board-domain feature capture of train/val clips (never test clips) at 29.7 cm (A4 long edge) and 36.4 cm
> (A4 diagonal), laptop speakers "Speakers (Realtek(R) Audio)" at 100 %, unmuted only during capture, phone
> monitoring OFF, buzzer muted; then shutdown. No evaluation claims from this session. Stop on any §5 condition.
> No retry, extra upload, reset, halt or peripheral experiment.
